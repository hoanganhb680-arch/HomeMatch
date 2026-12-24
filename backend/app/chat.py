import asyncio
import json
import logging
import time
from contextlib import AsyncExitStack, asynccontextmanager
from copy import deepcopy

from pydantic import ValidationError
from sqlalchemy import func, select

from .chat_research import ChatResearch, interrupt_search, resolve_search_turn, visible_research
from .db import (
    Message,
    Privacy,
    Receipt,
    ResearchJob,
    Run,
    RunEvent,
    Search,
    Snapshot,
    Thread,
    lock_account,
    uid,
)
from .elicitation import (
    SEARCH_QUESTION_DIRECTIVES,
    Envelope,
    advance,
    begin_turn_state,
    control,
    current_dialogue_state,
    fresh_state,
    missing,
    recap,
    resolved_fields,
)
from .fixture_agent import fixture_patch, fixture_reply
from .gemini_wire import GeminiReply, message_segments
from .mcp_tools import McpTools, ReadInput, UpdateInput
from .preferences import fingerprint
from .research_a2a import ResearchA2A

logger = logging.getLogger("homematch.chat")
DEADLINE_SECONDS = 10
FINAL_RESERVE = 0.5


class ChatError(Exception):
    def __init__(self, http_status, code, message):
        super().__init__(message)
        self.http_status, self.code = http_status, code


class BudgetExceeded(Exception):
    pass


class ModelUnavailable(Exception):
    """The provider is cooling down after consecutive overload responses."""


def initial_counters(mode):
    return {
        "model_mode": mode,
        "model_decisions": 0,
        "model_http_attempts": 0,
        "model_transport_retries": 0,
        "logical_tool_calls": 0,
        "tool_http_attempts": 0,
        "tool_transport_retries": 0,
        "get_preferences": 0,
        "update_preferences": 0,
        "graph_steps": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "queue_delay_ms": 0,
        "fallback": False,
        "envelope_errors": 0,
        "no_progress": 0,
    }


class Turn:
    def __init__(self, runtime, run, message, thread, profile):
        self.runtime = runtime
        self.run_id, self.owner, self.deadline = run.id, run.owner_id, run.deadline
        self.message, self.thread, self.profile = message, thread, profile
        self.counters = dict(run.counters)
        self.state = begin_turn_state(thread.state)
        self.seen = set()
        self.write_lock = asyncio.Lock()
        self.receipts = []
        self.unconfirmed_writes: set[str | None] = set()
        self.relative_conflict = False
        self.memory_consent_revision = run.memory_consent_revision
        self.memory_attempted = False
        self.memory_facts = []

    def remaining(self):
        remaining = self.deadline - time.time() - FINAL_RESERVE
        if remaining <= 0:
            raise BudgetExceeded("deadline")
        return remaining

    def decision(self):
        self.remaining()
        if self.counters["model_decisions"] >= 3:
            raise BudgetExceeded("model decisions")
        self.counters["model_decisions"] += 1
        self.counters["graph_steps"] += 1

    async def recall(self):
        if self.memory_attempted:
            return self.memory_facts
        self.memory_attempted = True
        try:
            self.memory_facts = await asyncio.wait_for(
                self.runtime.memory.retrieve(
                    self.owner,
                    self.thread.id,
                    self.message.text,
                    accepted_revision=self.memory_consent_revision,
                ),
                timeout=min(0.8, self.remaining()),
            )
        except Exception as exc:  # noqa: BLE001 - memory is optional.
            logger.info("chat_memory_fallback error_class=%s", type(exc).__name__)
        return self.memory_facts

    async def tool(self, name, arguments):
        async with self.write_lock:
            self.remaining()
            if name == "update_preferences" and self.relative_conflict:
                raise BudgetExceeded("relative update requires a new user decision")
            cls = {"get_preferences": ReadInput, "update_preferences": UpdateInput}[name]
            is_write = name == "update_preferences"
            try:
                arguments = cls.model_validate(arguments).model_dump(mode="json")
            except ValidationError:
                if is_write:
                    self.unconfirmed_writes.add(None)
                raise
            call_key = fingerprint([name, arguments])
            if call_key in self.seen:
                self.counters["no_progress"] += 1
                raise BudgetExceeded("no progress")
            self.seen.add(call_key)
            limit = 1 if name == "get_preferences" else 2
            if self.counters["logical_tool_calls"] >= 3 or self.counters[name] >= limit:
                raise BudgetExceeded("tool calls")
            if is_write:
                # A later unrelated success cannot resolve this intent. A retry with
                # newer versions may resolve it if the requested operations match.
                write_key = fingerprint(
                    {k: v for k, v in arguments.items() if k != "expected_versions"}
                )
                self.unconfirmed_writes.add(write_key)
            self.counters["logical_tool_calls"] += 1
            self.counters["graph_steps"] += 1
            self.counters[name] += 1
            self.runtime.progress(self, "tool.started", {"name": name})
            op_id = uid()
            for attempt in range(2):
                self.counters["tool_http_attempts"] += 1
                self.runtime.progress(self)
                try:
                    result = await self.runtime.mcp.call(
                        self.run_id, op_id, name, arguments, self.remaining()
                    )
                    break
                except (TimeoutError, OSError):
                    with self.runtime.sessions() as db:
                        committed = db.get(Receipt, (self.owner, op_id))
                        if committed and committed.run_id == self.run_id:
                            result = committed.result
                            break
                    if attempt or self.counters["tool_transport_retries"]:
                        raise
                    self.remaining()
                    self.counters["tool_transport_retries"] += 1
            self.runtime.progress(
                self, "tool.finished", {"name": name, "status": result.get("status", "SUCCESS")}
            )
            if name == "get_preferences" and result.get("scope") == "EFFECTIVE":
                self.profile = result
            if is_write:
                if result.get("status") in ("SUCCESS", "NO_CHANGE"):
                    self.unconfirmed_writes.discard(write_key)
                    self.receipts.append(result)
                    self.profile = result["snapshot"]
                else:
                    if result.get("snapshot"):
                        self.profile = result["snapshot"]
                    self.relative_conflict = result.get("status") in {
                        "VERSION_CONFLICT",
                        "NEEDS_CLARIFICATION",
                    } and any(
                        op.get("relative_delta") is not None for op in arguments["operations"]
                    )
            return result


class ChatRuntime:
    def __init__(self, sessions, preferences, memory, settings):
        self.sessions, self.preferences, self.memory, self.settings = (
            sessions,
            preferences,
            memory,
            settings,
        )
        self.mcp = McpTools(sessions, preferences, settings)
        self.tasks = {}
        self.capacity = asyncio.Semaphore(12)
        self.model = None
        self.research = ChatResearch(sessions, preferences)
        self.research_a2a = ResearchA2A(self.research)

    def mount_mcp(self, app):
        app.mount("/mcp", self.mcp.app)

    @asynccontextmanager
    async def lifespan(self):
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(self.mcp.lifespan())
            if self.settings.model_mode != "fixture":
                from .chat_model import LiveAgent

                self.model = await stack.enter_async_context(LiveAgent.open(self.settings))
            reaper = asyncio.create_task(self.recover())
            researcher = asyncio.create_task(self.research.serve())
            try:
                yield
            finally:
                reaper.cancel()
                researcher.cancel()
                pending = list(self.tasks.values())
                for task in pending:
                    task.cancel()
                await asyncio.gather(reaper, researcher, *pending, return_exceptions=True)

    @staticmethod
    def event(db, run, kind, payload):
        sequence = (
            db.scalar(select(func.max(RunEvent.sequence)).where(RunEvent.run_id == run.id)) or 0
        )
        db.add(RunEvent(run_id=run.id, sequence=sequence + 1, kind=kind, payload=payload))

    @staticmethod
    def owned_thread(db, owner, thread_id):
        thread = db.get(Thread, thread_id)
        if not thread or thread.owner_id != owner:
            raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập hội thoại.")
        return thread

    @staticmethod
    def owned_run(db, owner, run_id):
        run = db.get(Run, run_id)
        if not run or run.owner_id != owner:
            raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập lượt chat.")
        return run

    def receipts(self, db, run):
        return list(
            db.scalars(
                select(Receipt.result).where(
                    Receipt.run_id == run.id, Receipt.owner_id == run.owner_id
                )
            )
        )

    def report_receipts(self, db, run):
        receipts = self.receipts(db, run)
        published = {
            p["receipt"]["operation_id"]
            for p in db.scalars(
                select(RunEvent.payload).where(
                    RunEvent.run_id == run.id, RunEvent.kind == "profile.updated"
                )
            )
        }
        for receipt in receipts:
            if receipt["operation_id"] not in published:
                self.event(db, run, "profile.updated", {"receipt": receipt})
        return receipts

    def progress(self, turn, kind=None, payload=None):
        with self.sessions.begin() as db:
            lock_account(db, turn.owner)
            run = self.owned_run(db, turn.owner, turn.run_id)
            if run.cancelled or run.status != "RUNNING":
                raise BudgetExceeded("cancelled")
            run.counters = dict(turn.counters)
            if kind:
                self.event(db, run, kind, payload)
                self.report_receipts(db, run)

    async def start(
        self, owner, thread_id, request_id, content, *, parent_deadline=None, parent_usage=None
    ):
        """Parent limits can only be supplied by trusted runtime callers, outside HTTP inputs."""
        deadline = time.time() + DEADLINE_SECONDS
        if parent_deadline is not None:
            deadline = min(deadline, parent_deadline)
        counters = initial_counters(self.settings.model_mode)
        for key, consumed in (parent_usage or {}).items():
            if (
                key
                not in {
                    "model_decisions",
                    "model_http_attempts",
                    "model_transport_retries",
                    "logical_tool_calls",
                    "tool_http_attempts",
                    "tool_transport_retries",
                    "get_preferences",
                    "update_preferences",
                }
                or type(consumed) is not int
                or consumed < 0
            ):
                raise ValueError("invalid parent budget")
            counters[key] = consumed
        signature = fingerprint(content)
        with self.sessions.begin() as db:
            lock_account(db, owner)
            thread = self.owned_thread(db, owner, thread_id)
            previous = db.scalar(
                select(Run).where(Run.thread_id == thread_id, Run.request_id == request_id)
            )
            if previous:
                if previous.fingerprint != signature:
                    raise ChatError(
                        409, "REQUEST_MISMATCH", "Mã yêu cầu này đã dùng cho nội dung khác."
                    )
                return previous.id
            active = db.scalar(
                select(Run).where(Run.thread_id == thread_id, Run.status == "RUNNING")
            )
            if active:
                if time.time() < active.deadline:
                    raise ChatError(409, "RUN_ACTIVE", "Hội thoại đang xử lý một lượt khác.")
                self.finish(db, active, "FAILED", error="DEADLINE")
            if len(self.tasks) >= 48:
                raise ChatError(429, "QUEUE_FULL", "Hệ thống đang xử lý quá nhiều lượt chat.")
            consent = db.get(Privacy, owner)
            run = Run(
                id=uid(),
                thread_id=thread.id,
                request_id=request_id,
                memory_consent_revision=consent.consent_revision
                if consent and consent.memory_enabled
                else None,
                owner_id=owner,
                fingerprint=signature,
                status="RUNNING",
                deadline=deadline,
                counters=counters,
            )
            db.add(run)
            db.flush()
            db.add(Message(thread_id=thread.id, run_id=run.id, role="user", text=content))
            self.event(db, run, "run.accepted", {"request_id": request_id})
        self.tasks[run.id] = asyncio.create_task(self.execute(run.id))
        self.tasks[run.id].add_done_callback(lambda _: self.tasks.pop(run.id, None))
        return run.id

    async def conversation(self, owner, thread_id):
        with self.sessions() as db:
            row = db.execute(
                select(Thread, Search)
                .join(Search, Search.id == Thread.search_id)
                .where(Thread.id == thread_id, Thread.owner_id == owner, Search.owner_id == owner)
            ).one_or_none()
            if row is None:
                raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập hội thoại.")
            thread, search = row
            state = thread.state
            profile = self.preferences.snapshot(self.preferences.rows(db, owner, search.id))
            if state:
                state = current_dialogue_state(profile, state)
            messages = db.execute(
                select(
                    Message,
                    select(Receipt.operation_id)
                    .where(
                        Receipt.owner_id == owner,
                        Receipt.run_id == Message.run_id,
                        Receipt.result["status"].as_string() == "SUCCESS",
                    )
                    .exists()
                    .label("profile_written"),
                    ResearchJob,
                )
                .join(Run, Run.id == Message.run_id)
                .outerjoin(ResearchJob, ResearchJob.run_id == Run.id)
                .where(Message.thread_id == thread.id, Run.owner_id == owner)
                .order_by(Message.created_at, Message.id)
            )
            return {
                "id": thread.id,
                "search_id": thread.search_id,
                "title": thread.title,
                "created_at": thread.created_at,
                "search_title": search.title,
                "search_created_at": search.created_at,
                "state": state,
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "text": m.text,
                        "created_at": m.created_at,
                        **({"profile_written": written} if m.role == "assistant" else {}),
                        **(
                            {
                                "research": visible_research(research, profile["versions"]),
                                "research_job_id": research.id,
                                "research_expires_at": research.expires_at,
                                "research_versions": research.versions,
                            }
                            if m.role == "assistant" and research
                            else {}
                        ),
                    }
                    for m, written, research in messages
                ],
                "active_run_id": db.scalar(
                    select(Run.id).where(Run.thread_id == thread_id, Run.status == "RUNNING")
                ),
            }

    def view(self, db, run):
        result = dict(run.result)
        if job_id := result.get("research_job_id"):
            job = self.research.owned(db, run.owner_id, job_id)
            thread = self.owned_thread(db, run.owner_id, run.thread_id)
            profile = self.preferences.snapshot(
                self.preferences.rows(db, run.owner_id, thread.search_id)
            )
            result["research"] = visible_research(job, profile["versions"])
        if run.status == "RUNNING":
            result["receipts"] = self.receipts(db, run)
        return {
            "id": run.id,
            "run_id": run.id,
            "request_id": run.request_id,
            "status": run.status,
            "result": result,
            "counters": run.counters,
        }

    async def status(self, owner, run_id):
        with self.sessions() as db:
            return self.view(db, self.owned_run(db, owner, run_id))

    async def by_request(self, owner, thread_id, request_id):
        with self.sessions() as db:
            self.owned_thread(db, owner, thread_id)
            run = db.scalar(
                select(Run).where(Run.thread_id == thread_id, Run.request_id == request_id)
            )
            if not run:
                raise ChatError(404, "NOT_FOUND", "Chưa nhận yêu cầu này.")
            return self.view(db, run)

    async def cancel(self, owner, run_id):
        with self.sessions.begin() as db:
            lock_account(db, owner)
            run = self.owned_run(db, owner, run_id)
            if run.status == "RUNNING":
                run.cancelled = True
                self.finish(db, run, "CANCELLED")
            result = self.view(db, run)
        task = self.tasks.get(run_id)
        if task and not task.done():
            task.cancel()
        return result

    async def stream(self, run_id):
        after = 0
        while True:
            with self.sessions() as db:
                # Read status before events so completion cannot hide a concurrently appended final event.
                status = db.scalar(select(Run.status).where(Run.id == run_id))
                rows = list(
                    db.scalars(
                        select(RunEvent)
                        .where(RunEvent.run_id == run_id, RunEvent.sequence > after)
                        .order_by(RunEvent.sequence)
                    )
                )
            for row in rows:
                after = row.sequence
                data = dict(
                    row.payload,
                    run_id=run_id,
                    event_id=row.id,
                    sequence=after,
                    type=row.kind,
                    timestamp=row.timestamp,
                )
                yield f"id: {row.id}\nevent: {row.kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            if status != "RUNNING":
                return
            await asyncio.sleep(0.03)

    async def recover(self):
        while True:
            with self.sessions() as db:
                expired = db.execute(
                    select(Run.owner_id, Run.id)
                    .where(Run.status == "RUNNING", Run.deadline <= time.time())
                    .limit(100)
                ).all()
            for owner, run_id in expired:
                self.terminate(owner, run_id, "FAILED", error="DEADLINE")
            await asyncio.sleep(0.5)

    def terminate(self, owner, run_id, status, **kwargs):
        with self.sessions.begin() as db:
            lock_account(db, owner)
            run = self.owned_run(db, owner, run_id)
            if run.status == "RUNNING":
                self.finish(db, run, status, **kwargs)

    def finish(
        self, db, run, status, *, reply=None, counters=None, error=None, unconfirmed_write=False
    ):
        thread = self.owned_thread(db, run.owner_id, run.thread_id)
        source = db.scalar(select(Message).where(Message.run_id == run.id, Message.role == "user"))
        receipts = self.report_receipts(db, run)
        profile = self.preferences.snapshot(
            self.preferences.rows(db, run.owner_id, thread.search_id)
        )
        snapshot = Snapshot(
            id=uid(), owner_id=run.owner_id, search_id=thread.search_id, document=deepcopy(profile)
        )
        db.add(snapshot)
        counters = dict(counters or run.counters)
        state = (
            begin_turn_state(thread.state)
            if status == "COMPLETED"
            else (thread.state or fresh_state())
        )
        answer = Message(id=uid(), thread_id=thread.id, run_id=run.id, role="assistant")
        blocked_handoff = False
        search_origin = None
        if status == "COMPLETED":
            phase = "provider_envelope"
            question_proposed = False
            try:
                if isinstance(reply, GeminiReply):
                    provider_reply, reply = reply, None
                    question_proposed = bool(
                        provider_reply.questions or provider_reply.rejected_questions
                    )
                    segments = message_segments(source.text)
                    reply = provider_reply.envelope(segments)
                    directive = reply.user_directive
                    asking_for_search = directive and directive.kind in SEARCH_QUESTION_DIRECTIVES
                    resolved = resolved_fields(profile, include_defaults=not asking_for_search)
                    if resolved.intersection(reply.question_fields):
                        # A form edit can resolve even a first question during the model call.
                        questions = [q for q in provider_reply.questions if q.field not in resolved]
                        reply = provider_reply.model_copy(update={"questions": questions}).envelope(
                            segments
                        )
                if reply is None:
                    raise ValueError("missing or invalid structured reply")
                phase = "directive"
                if reply.question_control:
                    if reply.user_directive is None or reply.user_directive.kind not in {
                        "REQUEST_SEARCH",
                        "CONTINUE_SEARCH",
                        "DEFER_SEARCH",
                        "HANDOFF",
                    }:
                        raise ValueError("a separate question control requires a search directive")
                    # Apply question permissions before rendering the model's decision.
                    state = control(state, source.text, reply.question_control)
                if unconfirmed_write:
                    directive = reply.user_directive
                    if directive and directive.kind in {
                        "HANDOFF",
                        "REQUEST_SEARCH",
                        "CONTINUE_SEARCH",
                    }:
                        control(
                            state, source.text, directive
                        )  # Check grounding without applying the pause.
                        blocked_handoff = True
                        state = interrupt_search(state)
                        directive = None
                    reply = Envelope(
                        reply_text="Có mục chưa cập nhật được trong hồ sơ.",
                        user_directive=directive,
                    )
                pending = state.get("pending_search")
                dispatch = None
                phase = "search_intent"
                if not unconfirmed_write or (
                    reply.user_directive and reply.user_directive.kind == "DEFER_SEARCH"
                ):
                    reply, pending, dispatch = resolve_search_turn(
                        state, reply, profile, run.id, question_proposed=question_proposed
                    )
                phase = "write_claim"
                if reply.claims_profile_write:
                    raise ValueError("only the runtime may report persistence")
                phase = "dialogue_policy"
                state = advance(state, source.text, profile, reply, run.id, answer.id)
                if pending:
                    state["pending_search"] = pending
                else:
                    state.pop("pending_search", None)
                if dispatch:
                    search_origin = dispatch
                    state.update(
                        mode="PAUSED", stop_reason="HANDOFF_REQUESTED", pending_questions=[]
                    )
                answer.text = (
                    f"{recap(receipts)} {reply.reply_text}" if receipts else reply.reply_text
                )
            except ValueError:
                counters.update(
                    fallback=True,
                    envelope_errors=counters["envelope_errors"] + 1,
                    fallback_stage=counters.get("structured_error_stage", phase),
                    fallback_committed_writes=sum(
                        receipt["status"] == "SUCCESS" for receipt in receipts
                    ),
                )
                state = interrupt_search(state)
                directive = reply.user_directive if reply is not None else None
                if directive and directive.kind in {"STOP_QUESTIONS", "SKIP_REMAINDER"}:
                    try:
                        state = control(state, source.text, directive)
                    except ValueError:
                        pass
                reply = Envelope(reply_text=recap(receipts))
                state = control(state, source.text)
                if state["mode"] == "ACTIVE":
                    state.update(mode="PAUSED", stop_reason="ENVELOPE_INVALID")
                state.update(
                    last_applied_turn_id=run.id,
                    consecutive_question_turns=0,
                    pending_questions=[],
                    core_resolved=not missing(profile, state),
                )
                answer.text = reply.reply_text
            thread.state = state
        else:
            if state.get("pending_search"):
                thread.state = interrupt_search(state)
            base = "Đã dừng lượt chat." if status == "CANCELLED" else "Lượt chat đã gián đoạn."
            if error == "MODEL_UNAVAILABLE":
                base = "Dịch vụ xử lý hội thoại đang bận. Bạn có thể gửi lại tin nhắn."
            if error == "MODEL_DEADLINE":
                base = "Lượt xử lý hội thoại đã hết thời gian chờ. Bạn có thể gửi lại tin nhắn."
            answer.text = base + (" " + recap(receipts) if receipts else "")
        db.add(answer)
        self.memory.enqueue_turn(
            db,
            run.owner_id,
            thread.id,
            source,
            answer,
            accepted_revision=run.memory_consent_revision,
        )
        run.status = status
        run.counters = counters
        unresolved = missing(profile, state)
        items = profile["profile"]["items"]
        if (
            any(items.get(k, {}).get("state") == "KNOWN" for k in ("budget.max", "budget.target"))
            and items.get("budget.cost_scope", {}).get("state", "UNKNOWN") == "UNKNOWN"
        ):
            unresolved.append("budget.cost_scope")
        run.result = {
            "status": status,
            "text": answer.text,
            "profile_snapshot_ref": snapshot.id,
            "versions": profile["versions"],
            "unresolved_fields": unresolved,
            "handoff_requested": search_origin is not None,
            "committed_operation_ids": [r["operation_id"] for r in receipts],
            "receipts": receipts,
        }
        if blocked_handoff:
            run.result = dict(run.result, handoff_blocked_reason="UNCONFIRMED_PROFILE_WRITE")
        if run.result["handoff_requested"]:
            self.research_a2a.enqueue_chat(db, run, snapshot)
            run.result = dict(
                run.result, search_request_run_id=search_origin, research_job_id=run.id
            )
        if error:
            run.result = dict(run.result, error=error)
        if status == "COMPLETED":
            self.event(db, run, "message.delta", {"text": answer.text})
            self.event(
                db,
                run,
                "message.completed",
                {"message_id": answer.id, "text": answer.text, "result": run.result},
            )
        else:
            self.event(
                db,
                run,
                "run.cancelled" if status == "CANCELLED" else "run.failed",
                {"result": run.result},
            )

    async def execute(self, run_id):
        with self.sessions() as db:
            run = db.get(Run, run_id)
            thread = self.owned_thread(db, run.owner_id, run.thread_id)
            source = db.scalar(
                select(Message).where(Message.run_id == run_id, Message.role == "user")
            )
        turn = None
        try:
            async with (
                asyncio.timeout(max(0, run.deadline - time.time() - FINAL_RESERVE)),
                self.capacity,
            ):
                turn = Turn(self, run, source, thread, None)
                turn.counters["queue_delay_ms"] = round((time.time() - run.created_at) * 1000, 2)
                baseline = self.settings.benchmark_profile_tool

                if baseline:
                    result = await turn.tool("get_preferences", {"scope": "EFFECTIVE"})
                    if result.get("scope") != "EFFECTIVE":
                        raise ValueError("MCP profile unavailable")
                    memory = await turn.recall()
                else:
                    turn.profile = await asyncio.to_thread(
                        self.preferences.read, run.owner_id, thread.search_id
                    )
                    memory = []
                if self.model is not None:
                    reply = await self.model.invoke(turn, memory)
                else:
                    turn.decision()
                    turn.state = current_dialogue_state(turn.profile, turn.state)
                    patch = fixture_patch(source.text, turn.profile, turn.state)
                    if patch:
                        await turn.tool("update_preferences", patch)
                        turn.decision()
                    reply = fixture_reply(source.text, turn.profile, turn.state)
            self.terminate(
                run.owner_id,
                run_id,
                "COMPLETED",
                reply=reply,
                counters=turn.counters,
                unconfirmed_write=bool(turn.unconfirmed_writes),
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - finalize every accepted run after adapter failures.
            error = type(exc).__name__
            if turn:
                turn.counters["fallback"] = True
                trace = turn.counters.get("model_http_trace", [])
                if isinstance(exc, TimeoutError) and trace and trace[-1]["status"] is None:
                    error = "MODEL_DEADLINE"
                elif (
                    isinstance(exc, ModelUnavailable)
                    or getattr(exc, "code", None) == 503
                    or getattr(exc, "status_code", None) == 503
                ):
                    error = "MODEL_UNAVAILABLE"
            logger.warning(
                "chat_run_interrupted error=%s error_class=%s", error, type(exc).__name__
            )
            self.terminate(
                run.owner_id,
                run_id,
                "FAILED",
                error=error,
                counters=turn.counters if turn else None,
            )

    def coordinator_handoff(self, owner, run_id, *, expected_versions):
        """Resolve the server-owned run and immutable snapshot for an authorized Coordinator."""
        with self.sessions.begin() as db:
            lock_account(db, owner)
            run = self.owned_run(db, owner, run_id)
            thread = self.owned_thread(db, owner, run.thread_id)
            info = run.result
            if info.get("handoff_blocked_reason") == "UNCONFIRMED_PROFILE_WRITE":
                raise ChatError(
                    409, "UNCONFIRMED_PROFILE_WRITE", "Cần kiểm tra phần nhu cầu chưa lưu."
                )
            if run.status != "COMPLETED" or not info.get("handoff_requested"):
                raise ChatError(409, "NO_HANDOFF", "Lượt chat chưa yêu cầu bàn giao.")
            snapshot = db.get(Snapshot, info["profile_snapshot_ref"])
            if not snapshot or snapshot.owner_id != owner or snapshot.search_id != thread.search_id:
                raise ChatError(403, "FORBIDDEN", "Không có quyền truy cập bản chụp.")
            current = self.preferences.snapshot(self.preferences.rows(db, owner, thread.search_id))
            if (
                expected_versions != snapshot.document["versions"]
                or expected_versions != current["versions"]
            ):
                raise ChatError(
                    409, "VERSION_CONFLICT", "Nhu cầu đã thay đổi. Vui lòng kiểm tra lại."
                )
            return {
                k: info[k]
                for k in (
                    "status",
                    "profile_snapshot_ref",
                    "versions",
                    "unresolved_fields",
                    "handoff_requested",
                    "committed_operation_ids",
                )
            } | {
                "run_id": run.id,
                "agent_key": "preference",
                "global_deadline": run.deadline,
                "remaining_model_decisions": max(0, 3 - run.counters["model_decisions"]),
                "remaining_tool_calls": max(0, 3 - run.counters["logical_tool_calls"]),
            }
