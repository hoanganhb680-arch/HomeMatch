import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import or_, select, text
from sqlalchemy.exc import SQLAlchemyError

from .auth import COOKIE_NAME, PRIMARY_DEMO_ACCOUNT, authenticate, logout
from .catalog import CatalogService, mount_catalog
from .chat import ChatError, ChatRuntime
from .chat_research import ACTIVE, ResearchError
from .db import Message, Run, Search, Thread, build_engine, lock_account, make_session_factory
from .domain import Mutation, Versions, catalog
from .durable_hitl import DurableHitlService, mount_hitl
from .memory import MemoryConflict, MemoryService
from .offer_questions import mount_questions
from .personal_access import describe, mount_access
from .preferences import PreferenceService, RestorePreview, Result
from .publisher_locality import region_options
from .research_a2a import mount_a2a
from .research_assessment import Assessment, AssessmentRequest, assess_listing
from .research_geo import mount_geo
from .research_pilot import HanoiSearchRequest, PilotRequest
from .saved_offers import SavedOfferService, mount_saved_offers
from .settings import Settings
from .telemetry import GenAITelemetry

READ_SCOPE = Literal[
    "effective", "current_search", "persistent", "EFFECTIVE", "CURRENT_SEARCH", "PERSISTENT"
]
STATUS_CODES = {
    "SUCCESS": 200,
    "NO_CHANGE": 200,
    "INVALID_INPUT": 422,
    "NEEDS_CLARIFICATION": 422,
    "VERSION_CONFLICT": 409,
    "FORBIDDEN": 403,
    "SERVICE_UNAVAILABLE": 503,
    "UNKNOWN_OUTCOME": 503,
}
logger = logging.getLogger("homematch.api")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConversationInput(Input):
    title: str = Field(default="Cuộc trò chuyện mới", min_length=1, max_length=160)
    search_id: UUID | None = None
    search_title: str | None = Field(default=None, min_length=1, max_length=160)


class MessageInput(Input):
    request_id: UUID
    content: str = Field(min_length=1, max_length=4_000)
    attached_listing_id: UUID | None = None


class RestoreInput(Input):
    revision_id: UUID
    operation_id: UUID
    expected_versions: Versions


class RegionRequest(Input):
    area: str = Field(min_length=1, max_length=160)


class ResearchRequest(HanoiSearchRequest):
    expected_versions: Versions
    request_id: UUID


class VersionCheck(Input):
    expected_versions: Versions


class RefreshRequest(VersionCheck):
    request_id: UUID


class PrivacyInput(Input):
    memory_enabled: StrictBool


class AgentOrchestrateInput(Input):
    search_id: UUID
    message: str = Field(min_length=1, max_length=4_000)
    pasted_text: str | None = Field(default=None, max_length=12_000)
    attached_listing_id: UUID | None = None


class OAuthTokenExchangeInput(Input):
    grant_type: Literal["authorization_code"] = "authorization_code"
    code: str = Field(min_length=10, max_length=256)
    client_id: str = Field(min_length=1, max_length=120)
    code_verifier: str = Field(min_length=43, max_length=128)
    resource: str = Field(min_length=1, max_length=512)


def thread_view(row: Thread, search: Search, first_text: str | None = None) -> dict:
    preview = " ".join(first_text.split()) if first_text else ""
    if len(preview) > 72:
        preview = preview[:71].rstrip() + "…"
    return {
        **({"preview": preview} if preview else {}),
        "id": row.id,
        "search_id": row.search_id,
        "title": row.title,
        "created_at": row.created_at,
        "search_title": search.title,
        "search_created_at": search.created_at,
    }


def result_response(result: Result):
    return JSONResponse(result.model_dump(mode="json"), status_code=STATUS_CODES[result.status])


def _inspect_json_payload(raw: bytes, *, max_depth: int) -> tuple[bool, bool]:
    """Iteratively inspect JSON payload for NUL bytes and excessive nesting depth (zero RecursionError)."""
    has_raw_nul = b"\x00" in raw
    try:
        parsed = json.loads(raw)
    except RecursionError:
        return has_raw_nul, True
    except (ValueError, UnicodeDecodeError):
        return has_raw_nul, False

    stack: list[tuple[object, int]] = [(parsed, 0)]
    has_nul = has_raw_nul
    while stack:
        current, depth = stack.pop()
        if depth > max_depth:
            return has_nul, True
        if isinstance(current, str):
            if "\x00" in current:
                has_nul = True
        elif isinstance(current, dict):
            next_depth = depth + 1
            for k, v in current.items():
                if isinstance(k, str) and "\x00" in k:
                    has_nul = True
                stack.append((v, next_depth))
        elif isinstance(current, list):
            next_depth = depth + 1
            for item in current:
                stack.append((item, next_depth))
    return has_nul, False


def _register_middleware_and_errors(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.url.path.startswith("/v1/")
            and request.method in ("POST", "PATCH", "DELETE")
            and origin
            and origin.rstrip("/") != settings.auth_origin.rstrip("/")
        ):
            return JSONResponse({"status": "FORBIDDEN"}, status_code=403)
        if request.url.path.startswith("/v1/"):
            if "\x00" in request.url.path or any(
                "\x00" in v for v in request.query_params.values()
            ):
                return JSONResponse(
                    {"status": "INVALID_INPUT", "detail": "Dữ liệu chứa ký tự không hợp lệ."},
                    status_code=422,
                )
            if request.method in ("POST", "PATCH", "PUT", "DELETE"):
                raw_cl = request.headers.get("content-length")
                if raw_cl and raw_cl.isdigit() and int(raw_cl) > settings.max_request_body_bytes:
                    return JSONResponse(
                        {
                            "status": "PAYLOAD_TOO_LARGE",
                            "detail": "Nội dung gửi lên vượt quá giới hạn cho phép.",
                        },
                        status_code=413,
                    )
                raw = await request.body()
                if len(raw) > settings.max_request_body_bytes:
                    return JSONResponse(
                        {
                            "status": "PAYLOAD_TOO_LARGE",
                            "detail": "Nội dung gửi lên vượt quá giới hạn cho phép.",
                        },
                        status_code=413,
                    )
                content_type = (request.headers.get("content-type") or "").lower()
                if raw and "application/json" in content_type:
                    has_nul, depth_exceeded = _inspect_json_payload(
                        raw, max_depth=settings.max_json_depth
                    )
                    if has_nul or depth_exceeded:
                        return JSONResponse(
                            {
                                "status": "INVALID_INPUT",
                                "detail": "Dữ liệu chứa ký tự hoặc cấu trúc không hợp lệ.",
                            },
                            status_code=422,
                        )
        response = await call_next(request)
        if request.url.path.startswith("/v1/auth/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_, error: RequestValidationError):
        return JSONResponse(
            {
                "status": "INVALID_INPUT",
                "errors": [
                    {"loc": entry["loc"], "type": entry["type"]} for entry in error.errors()
                ],
            },
            status_code=422,
        )

    @app.exception_handler(ResearchError)
    @app.exception_handler(ChatError)
    async def chat_error(_, error: ChatError):
        return JSONResponse(
            {"status": error.code, "detail": str(error)}, status_code=error.http_status
        )

    @app.exception_handler(MemoryConflict)
    async def memory_error(_, error: MemoryConflict):
        return JSONResponse({"status": "MEMORY_CONFLICT", "detail": str(error)}, status_code=409)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, error):
        logger.warning(
            "database_error method=%s error_class=%s", request.method, type(error).__name__
        )
        status = (
            "UNKNOWN_OUTCOME"
            if request.method in ("PATCH", "POST", "DELETE")
            else "SERVICE_UNAVAILABLE"
        )
        return JSONResponse({"status": status}, status_code=503)


def _make_principal(sessions, settings: Settings):
    def principal(request: Request) -> str:
        owner_id = authenticate(sessions, request.cookies.get(COOKIE_NAME))
        if not owner_id or (settings.demo_username and owner_id != PRIMARY_DEMO_ACCOUNT):
            raise HTTPException(401, "Bạn cần đăng nhập.")
        expected = request.headers.get("x-homematch-account")
        if expected is not None and expected != owner_id:
            raise ChatError(409, "AUTH_SESSION_CHANGED", "Phiên đăng nhập đã đổi.")
        return owner_id

    return principal


def _mount_auth(app: FastAPI, sessions, settings: Settings, principal) -> None:
    @app.post("/v1/auth/logout")
    def auth_logout(request: Request, response: Response):
        if "x-homematch-account" in request.headers:
            principal(request)
        logout(sessions, request.cookies.get(COOKIE_NAME))
        response.delete_cookie(
            COOKIE_NAME, httponly=True, secure=settings.secure_cookie, samesite="strict"
        )
        return {"status": "SUCCESS"}

    @app.get("/v1/auth/session")
    def auth_session(owner: str = Depends(principal)):
        return describe(sessions, settings, owner)


def _mount_conversations(
    app: FastAPI, sessions, preferences: PreferenceService, chat: ChatRuntime, principal
) -> None:
    @app.get("/v1/conversations")
    def conversations(owner: str = Depends(principal), q: str = Query(default="", max_length=120)):
        owned_messages = (
            select(Message.text)
            .join(Run, Run.id == Message.run_id)
            .where(Message.thread_id == Thread.id, Run.owner_id == owner)
        )
        first_user_text = (
            owned_messages.where(Message.role == "user")
            .order_by(Message.created_at, Message.id)
            .limit(1)
            .scalar_subquery()
        )
        statement = (
            select(Thread, Search, first_user_text)
            .join(Search, Search.id == Thread.search_id)
            .where(Thread.owner_id == owner, Search.owner_id == owner)
        )
        query = q.strip()
        if query:
            matches = owned_messages.where(Message.text.icontains(query, autoescape=True)).exists()
            statement = statement.where(
                or_(Thread.title.icontains(query, autoescape=True), matches)
            )
        with sessions() as db:
            rows = db.execute(
                statement.order_by(Thread.created_at.desc(), Thread.id.desc()).limit(100)
            )
            return {
                "conversations": [
                    thread_view(thread, search, first_text) for thread, search, first_text in rows
                ]
            }

    @app.post("/v1/conversations", status_code=201)
    def new_conversation(body: ConversationInput, owner: str = Depends(principal)):
        with sessions.begin() as db:
            lock_account(db, owner)
            if body.search_id:
                search = preferences.owned_search(db, owner, str(body.search_id))
                if search is None:
                    raise HTTPException(403, "Bạn không có quyền truy cập đợt tìm nhà.")
            else:
                search = Search(owner_id=owner, title=body.search_title or body.title)
                db.add(search)
                db.flush()
            thread = Thread(owner_id=owner, search_id=search.id, title=body.title)
            db.add(thread)
            db.flush()
            return thread_view(thread, search)

    @app.get("/v1/conversations/{thread_id}")
    async def conversation(thread_id: UUID, owner: str = Depends(principal)):
        return await chat.conversation(owner, str(thread_id))

    @app.post("/v1/conversations/{thread_id}/messages:stream")
    async def message_stream(thread_id: UUID, body: MessageInput, owner: str = Depends(principal)):
        run_id = await chat.start(
            owner,
            str(thread_id),
            str(body.request_id),
            body.content,
            attached_listing_id=str(body.attached_listing_id) if body.attached_listing_id else None,
        )
        return StreamingResponse(
            chat.stream(run_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )

    @app.get("/v1/conversations/{thread_id}/runs/by-request/{request_id}")
    async def run_by_request(thread_id: UUID, request_id: UUID, owner: str = Depends(principal)):
        return await chat.by_request(owner, str(thread_id), str(request_id))

    @app.get("/v1/runs/{run_id}")
    async def run_status(run_id: UUID, owner: str = Depends(principal)):
        return await chat.status(owner, str(run_id))

    @app.post("/v1/runs/{run_id}:cancel")
    async def run_cancel(run_id: UUID, owner: str = Depends(principal)):
        return await chat.cancel(owner, str(run_id))


def _mount_preferences(app: FastAPI, preferences: PreferenceService, principal) -> None:
    @app.get("/v1/preferences/catalog", dependencies=[Depends(principal)])
    def field_catalog():
        return {"fields": catalog()}

    @app.get("/v1/preferences")
    def profile(search_id: UUID, scope: READ_SCOPE = "effective", owner: str = Depends(principal)):
        value = preferences.read(owner, str(search_id), scope.upper())
        if value is None:
            raise HTTPException(403, "Bạn không có quyền truy cập hồ sơ.")
        return value

    @app.patch("/v1/preferences", response_model=Result)
    def patch_profile(search_id: UUID, body: Mutation, owner: str = Depends(principal)):
        return result_response(preferences.update(owner, str(search_id), body))

    @app.get("/v1/preferences/revisions")
    def history(search_id: UUID, owner: str = Depends(principal)):
        value = preferences.history(owner, str(search_id))
        if value is None:
            raise HTTPException(403, "Bạn không có quyền truy cập lịch sử.")
        return {"revisions": value}

    @app.get(
        "/v1/preferences/revisions/{revision_id}/restore-preview", response_model=RestorePreview
    )
    def restore_preview(revision_id: UUID, search_id: UUID, owner: str = Depends(principal)):
        value = preferences.restore_preview(owner, str(search_id), str(revision_id))
        if value is None:
            raise HTTPException(403, "Bạn không có quyền khôi phục thay đổi này.")
        return value

    @app.post("/v1/preferences:restore", response_model=Result)
    def restore(search_id: UUID, body: RestoreInput, owner: str = Depends(principal)):
        return result_response(
            preferences.restore(
                owner,
                str(search_id),
                str(body.revision_id),
                str(body.operation_id),
                body.expected_versions.model_dump(),
            )
        )


def _mount_research(
    app: FastAPI, preferences: PreferenceService, chat: ChatRuntime, principal
) -> None:
    @app.post("/v1/research/assessments:preview", response_model=Assessment)
    def preview_listing(body: AssessmentRequest, search_id: UUID, owner: str = Depends(principal)):
        profile = preferences.read(owner, str(search_id))
        if profile is None:
            raise ChatError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
        if body.expected_versions.model_dump() != profile["versions"]:
            raise ChatError(
                409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi. Hãy tải lại trước khi đối chiếu."
            )
        return assess_listing(profile, body.listing)

    @app.post("/v1/localities/regions", dependencies=[Depends(principal)])
    def research_regions(body: RegionRequest):
        return {"regions": region_options(body.area.strip())}

    @app.post("/v1/research/jobs", status_code=202)
    def submit_job(body: ResearchRequest, search_id: UUID, owner: str = Depends(principal)):
        return chat.research.submit(
            owner,
            str(body.request_id),
            body.expected_versions.model_dump(),
            search_id=str(search_id),
            inputs=body.model_dump(include={"area", "max_rent_vnd"}, exclude_unset=True),
        )

    @app.post("/v1/research/jobs/{job_id}/alternatives/{index}/try", status_code=202)
    def try_alternative(
        job_id: UUID, index: int, body: RefreshRequest, owner: str = Depends(principal)
    ):
        return chat.research.submit(
            owner,
            str(body.request_id),
            body.expected_versions.model_dump(),
            trial=(str(job_id), index),
        )

    @app.get("/v1/research/jobs")
    def research_history(
        search_id: UUID, before: UUID | None = None, owner: str = Depends(principal)
    ):
        return chat.research.history(owner, str(search_id), before=str(before) if before else None)

    @app.get("/v1/research/jobs/by-request/{request_id}")
    def reconcile_research(request_id: UUID, search_id: UUID, owner: str = Depends(principal)):
        return chat.research.by_request(owner, str(search_id), str(request_id))

    @app.get("/v1/research/jobs/{job_id}")
    def research_status(job_id: UUID, owner: str = Depends(principal)):
        return chat.research.get(owner, str(job_id))

    @app.post("/v1/research/jobs/{job_id}/cancel")
    def cancel_research(job_id: UUID, owner: str = Depends(principal)):
        return chat.research.get(owner, str(job_id), cancel=True)

    @app.post("/v1/research/jobs/{job_id}/reassess")
    def reassess_research(job_id: UUID, body: VersionCheck, owner: str = Depends(principal)):
        return chat.research.reassess(owner, str(job_id), body.expected_versions.model_dump())

    @app.post("/v1/research/jobs/{job_id}/refresh", status_code=202)
    def refresh_research(job_id: UUID, body: RefreshRequest, owner: str = Depends(principal)):
        return chat.research.submit(
            owner, str(body.request_id), body.expected_versions.model_dump(), refresh=str(job_id)
        )

    async def search_owned_listings(body, search_id, owner, area):
        expected = body.expected_versions.model_dump() if body.expected_versions else None
        job = chat.research.submit(
            owner,
            str(uuid4()),
            expected,
            search_id=str(search_id),
            origin="PILOT" if area is None else "LEGACY",
            inputs={"area": area, "max_rent_vnd": body.max_rent_vnd},
        )
        while job["status"] in ACTIVE:
            if not await chat.research.process_one(job["id"]):
                await asyncio.sleep(0.25)
            job = chat.research.get(owner, job["id"])
        if job["status"] == "STALE":
            raise ResearchError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi trong lúc tìm.")
        if report := job.get("report"):
            return report | {"versions": job["versions"]}
        raise ResearchError(503, "SOURCE_UNAVAILABLE", "Chưa đọc được nguồn tin thuê.")

    @app.post("/v1/research/pilots/ptit-ha-dong", deprecated=True)
    async def pilot(body: PilotRequest, search_id: UUID, owner: str = Depends(principal)):
        return await search_owned_listings(body, search_id, owner, None)

    @app.post("/v1/research/hanoi", deprecated=True)
    @app.post("/v1/research/listings")
    async def rental_listings(
        body: HanoiSearchRequest, search_id: UUID, owner: str = Depends(principal)
    ):
        return await search_owned_listings(
            body, search_id, owner, body.area.strip() if body.area is not None else None
        )


def _mount_privacy(
    app: FastAPI, sessions, settings: Settings, memory: MemoryService, principal
) -> None:
    @app.get("/v1/privacy")
    def get_privacy(owner: str = Depends(principal)):
        return memory.status(owner)

    @app.patch("/v1/privacy")
    def patch_privacy(body: PrivacyInput, owner: str = Depends(principal)):
        if body.memory_enabled and describe(sessions, settings, owner).get("guest"):
            raise HTTPException(403, "Tạo tài khoản để có thể quản lý bộ nhớ sau khi hết phiên.")
        return memory.set_enabled(owner, body.memory_enabled)

    @app.delete("/v1/memory/long-term", status_code=202)
    def delete_memory(owner: str = Depends(principal)):
        return memory.delete(owner)

    @app.get("/v1/memory/deletion-status")
    def deletion_status(owner: str = Depends(principal)):
        return memory.status(owner)["deletion"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = build_engine(settings.database_url)
    sessions = make_session_factory(engine)
    preferences = PreferenceService(sessions)
    memory = MemoryService(sessions, engine, settings)
    chat = ChatRuntime(sessions, preferences, memory, settings)
    saved_offers = SavedOfferService(sessions, preferences, settings)
    catalog_service = CatalogService(sessions, preferences, saved_offers, settings)
    chat.research.on_report_completed = catalog_service.ingest_report
    from .agents import MultiAgentOrchestrator
    from .auth import record_security_event
    from .mcp_auth import McpAuthError, protected_resource_metadata
    from .mcp_tools import McpV2Bus
    from .memory import ProceduralMemoryStore

    def _audit(event: str, detail: dict):
        record_security_event(sessions, event, detail=detail)

    telemetry = GenAITelemetry()
    procedural_memory = ProceduralMemoryStore()
    orchestrator = MultiAgentOrchestrator(
        preferences=preferences,
        catalog=catalog_service,
        saved_offers=saved_offers,
        audit_hook=_audit,
        telemetry=telemetry,
    )
    mcp_v2 = McpV2Bus(
        sessions,
        preferences,
        catalog_service,
        saved_offers,
        settings,
        audit_hook=_audit,
        telemetry=telemetry,
    )

    @asynccontextmanager
    async def lifespan(_):
        try:
            async with chat.lifespan(), mcp_v2.app.router.lifespan_context(mcp_v2.app):
                yield
        finally:
            engine.dispose()

    app = FastAPI(title="HomeMatch 2.0", version="2.0", lifespan=lifespan)
    app.state.sessions = sessions
    app.state.chat = chat
    app.state.memory = memory
    app.state.procedural_memory = procedural_memory
    app.state.telemetry = telemetry
    app.state.catalog = catalog_service
    app.state.orchestrator = orchestrator
    app.state.mcp_v2 = mcp_v2
    # Mount specific `/mcp/v2` BEFORE `/mcp` so Starlette's prefix matcher never shadows `/mcp/v2`!
    app.mount("/mcp/v2", mcp_v2.http_app)
    chat.mount_mcp(app)

    @app.get("/.well-known/oauth-protected-resource")
    def oauth_protected_resource():
        return protected_resource_metadata(settings.auth_origin)

    @app.post("/v1/oauth/token")
    def oauth_token(body: OAuthTokenExchangeInput):
        try:
            return mcp_v2.authority.exchange_authorization_code(
                code=body.code,
                client_id=body.client_id,
                code_verifier=body.code_verifier,
                resource=body.resource,
            )
        except McpAuthError as exc:
            headers = {"WWW-Authenticate": exc.www_authenticate} if exc.www_authenticate else None
            raise HTTPException(exc.status_code, exc.detail, headers=headers) from None

    _register_middleware_and_errors(app, settings)
    principal = _make_principal(sessions, settings)

    @app.get("/healthz")
    def health():
        with engine.connect() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok"}

    mount_a2a(
        app,
        chat.research_a2a,
        principal,
        settings.auth_origin,
        signing_key=chat.mcp.key,
        oauth_authority=mcp_v2.authority,
    )
    mount_access(app, sessions, settings, principal)
    mount_questions(app, chat.research, principal, settings)
    _mount_auth(app, sessions, settings, principal)
    _mount_conversations(app, sessions, preferences, chat, principal)
    _mount_preferences(app, preferences, principal)
    mount_geo(app, principal, settings=settings)
    _mount_research(app, preferences, chat, principal)
    mount_saved_offers(app, saved_offers, principal)
    mount_catalog(app, catalog_service, principal)
    mount_hitl(app, DurableHitlService(sessions), principal)
    _mount_privacy(app, sessions, settings, memory, principal)

    @app.get("/v1/observability/summary")
    def observability_summary(_owner: str = Depends(principal)):
        return telemetry.summary()

    @app.post("/v1/agents/orchestrate")
    async def orchestrate_agents(body: AgentOrchestrateInput, owner: str = Depends(principal)):
        if preferences.read(owner, str(body.search_id)) is None:
            raise HTTPException(403, "Bạn không có quyền truy cập đợt tìm nhà này.")
        attached_listing = None
        if body.attached_listing_id:
            from .db import CatalogListing

            with sessions() as db:
                row = db.get(CatalogListing, str(body.attached_listing_id))
                if row is not None and row.expires_at > time.time():
                    attached_listing = {
                        "id": row.id,
                        "source": row.source,
                        "title": row.title,
                        "address": row.address,
                        "rent_vnd": row.rent_vnd,
                        "room_fee_vnd": row.room_fee_vnd,
                        "person_fee_vnd": row.person_fee_vnd,
                        "floor_area_m2": row.floor_area_m2,
                    }
        return await orchestrator.ainvoke(
            owner_id=owner,
            search_id=str(body.search_id),
            user_message=body.message,
            pasted_text=body.pasted_text,
            attached_listing_untrusted=attached_listing,
        )

    return app


app = create_app()
