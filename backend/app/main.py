import logging
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import or_, select, text
from sqlalchemy.exc import SQLAlchemyError

from .auth import COOKIE_NAME, SESSION_SECONDS, authenticate, login, logout
from .chat import ChatError, ChatRuntime
from .db import Message, Run, Search, Thread, build_engine, lock_account, make_session_factory
from .domain import Mutation, Versions, catalog
from .memory import MemoryConflict, MemoryService
from .preferences import PreferenceService, RestorePreview, Result
from .research_assessment import Assessment, AssessmentRequest, assess_listing
from .research_pilot import HanoiSearchRequest, PilotRequest, discover
from .settings import Settings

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


class LoginInput(Input):
    account: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200, repr=False)


class ConversationInput(Input):
    title: str = Field(default="Cuộc trò chuyện mới", min_length=1, max_length=160)
    search_id: UUID | None = None
    search_title: str | None = Field(default=None, min_length=1, max_length=160)


class MessageInput(Input):
    request_id: UUID
    content: str = Field(min_length=1, max_length=4_000)


class RestoreInput(Input):
    revision_id: UUID
    operation_id: UUID
    expected_versions: Versions


class PrivacyInput(Input):
    memory_enabled: StrictBool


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


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = build_engine(settings.database_url)
    sessions = make_session_factory(engine)
    preferences = PreferenceService(sessions)
    memory = MemoryService(sessions, engine, settings)
    chat = ChatRuntime(sessions, preferences, memory, settings)

    @asynccontextmanager
    async def lifespan(_):
        try:
            async with chat.lifespan():
                yield
        finally:
            engine.dispose()

    app = FastAPI(title="HomeMatch F01", version="1.1", lifespan=lifespan)
    app.state.sessions = sessions
    app.state.chat = chat
    app.state.memory = memory
    chat.mount_mcp(app)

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
        return await call_next(request)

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

    def principal(request: Request) -> str:
        owner_id = authenticate(sessions, request.cookies.get(COOKIE_NAME))
        if not owner_id:
            raise HTTPException(401, "Bạn cần đăng nhập.")
        expected = request.headers.get("x-homematch-account")
        if expected is not None and expected != owner_id:
            raise ChatError(409, "AUTH_SESSION_CHANGED", "Phiên đăng nhập đã đổi.")
        return owner_id

    @app.get("/healthz")
    def health():
        with engine.connect() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.post("/v1/auth/login")
    def auth_login(body: LoginInput, response: Response):
        token = login(sessions, body.account, body.password)
        if not token:
            raise HTTPException(401, "Tài khoản hoặc mật khẩu không đúng.")
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=SESSION_SECONDS,
            httponly=True,
            secure=settings.secure_cookie,
            samesite="strict",
        )
        return {"account": body.account}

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
        return {"account": owner, "model_mode": settings.model_mode}

    @app.get("/v1/preferences/catalog")
    def field_catalog(owner: str = Depends(principal)):
        return {"fields": catalog()}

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
        run_id = await chat.start(owner, str(thread_id), str(body.request_id), body.content)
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

    @app.post("/v1/research/pilots/ptit-ha-dong")
    async def pilot(body: PilotRequest, search_id: UUID, owner: str = Depends(principal)):
        return await search_owned_listings(body, search_id, owner, None)

    @app.post("/v1/research/hanoi")
    async def hanoi(body: HanoiSearchRequest, search_id: UUID, owner: str = Depends(principal)):
        return await search_owned_listings(body, search_id, owner, body.area.strip())

    async def search_owned_listings(
        body: PilotRequest, search_id: UUID, owner: str, area: str | None
    ):
        profile = preferences.read(owner, str(search_id))
        if profile is None:
            raise ChatError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
        maximum = profile["profile"]["items"].get("budget.max", {})
        versions = profile["versions"]
        if body.expected_versions and body.expected_versions.model_dump() != versions:
            raise ChatError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi trước khi tìm.")
        ceiling = body.max_rent_vnd
        if maximum.get("state") == "KNOWN" and maximum.get("strength") == "HARD":
            ceiling = maximum["value"] if ceiling is None else min(ceiling, maximum["value"])
        result = await discover(ceiling, area, document=profile["profile"])
        current = preferences.read(owner, str(search_id))
        if current is None:
            raise ChatError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
        if current["versions"] != versions:
            raise ChatError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi trong lúc tìm.")
        return result | {"versions": versions}

    @app.get("/v1/privacy")
    def get_privacy(owner: str = Depends(principal)):
        return memory.status(owner)

    @app.patch("/v1/privacy")
    def patch_privacy(body: PrivacyInput, owner: str = Depends(principal)):
        return memory.set_enabled(owner, body.memory_enabled)

    @app.delete("/v1/memory/long-term", status_code=202)
    def delete_memory(owner: str = Depends(principal)):
        return memory.delete(owner)

    @app.get("/v1/memory/deletion-status")
    def deletion_status(owner: str = Depends(principal)):
        return memory.status(owner)["deletion"]

    return app


app = create_app()
