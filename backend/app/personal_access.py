"""Personal accounts keep their original guest owner, including all search bindings."""

import secrets
import time
from uuid import uuid4

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from .auth import (
    COOKIE_NAME,
    DEMO_ACCOUNTS,
    PRIMARY_DEMO_ACCOUNT,
    SESSION_SECONDS,
    authenticate,
    check_password_strength,
    hash_password,
    login,
    logout,
    new_session,
    password_matches,
    record_security_event,
    token_hash,
)
from .db import (
    Account,
    LoginSession,
    Message,
    Outbox,
    PersonalAccess,
    Privacy,
    Profile,
    Receipt,
    ResearchBinding,
    ResearchJob,
    Revision,
    Run,
    RunEvent,
    SavedOffer,
    Search,
    Snapshot,
    Thread,
    lock_account,
)
from .rate_limit import SlidingWindowRateLimiter


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200, repr=False)


class Registration(Credentials):
    account: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,59}$")
    password: str = Field(min_length=15, max_length=200, repr=False)

    @field_validator("account")
    @classmethod
    def canonical_name(cls, value):
        return value.lower()

    @model_validator(mode="after")
    def verify_password_strength(self):
        issue = check_password_strength(self.password, username=self.account)
        if issue:
            raise ValueError(issue)
        return self


class Recovery(Registration):
    code: str = Field(min_length=1, max_length=128, repr=False)


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    password: str = Field(min_length=1, max_length=200, repr=False)


def describe(sessions, settings, owner):
    info = {"account": owner, "model_mode": settings.model_mode}
    with sessions() as db:
        access = db.get(PersonalAccess, owner)
        if access:
            info.update(
                display_name=access.username or "Khách", personal=True, guest=not access.username
            )
        elif settings.demo_username:
            info["display_name"] = settings.demo_username
    return info


def issue_code(access):
    code = secrets.token_urlsafe(32)
    access.recovery_hash = token_hash(code)
    return code


def cleanup_expired_guests_and_sessions(
    sessions,
    *,
    now: float | None = None,
    retention_seconds: int = 604_800,
) -> dict[str, int]:
    """Delete expired login sessions and abandoned guest accounts while preserving registered users."""
    ts = now if now is not None else time.time()
    cutoff = ts - max(0, int(retention_seconds))
    expired_guests_removed = 0

    with sessions.begin() as db:
        guest_ids = list(
            db.scalars(select(PersonalAccess.owner_id).where(PersonalAccess.username.is_(None)))
        )

        for owner in guest_ids:
            account = lock_account(db, owner)
            if account is None:
                continue
            access = db.get(PersonalAccess, owner)
            # Re-verify inside lock so a concurrent registration is NEVER deleted.
            if access is None or access.username is not None:
                continue
            session_expiries = list(
                db.scalars(select(LoginSession.expires_at).where(LoginSession.owner_id == owner))
            )
            if any(exp > ts for exp in session_expiries):
                continue
            if any(exp > cutoff for exp in session_expiries):
                continue

            search_times = list(
                db.scalars(select(Search.created_at).where(Search.owner_id == owner))
            )
            if any(created > cutoff for created in search_times):
                continue

            active_run = db.scalar(
                select(Run.id).where(Run.owner_id == owner, Run.status == "RUNNING").limit(1)
            )
            active_job = db.scalar(
                select(ResearchJob.id)
                .where(
                    ResearchJob.owner_id == owner,
                    ResearchJob.status.in_(("QUEUED", "READING")),
                )
                .limit(1)
            )
            if active_run is not None or active_job is not None:
                continue

            run_ids = list(db.scalars(select(Run.id).where(Run.owner_id == owner)))
            thread_ids = list(db.scalars(select(Thread.id).where(Thread.owner_id == owner)))
            profile_ids = list(db.scalars(select(Profile.id).where(Profile.owner_id == owner)))

            db.execute(delete(SavedOffer).where(SavedOffer.owner_id == owner))
            db.execute(delete(Outbox).where(Outbox.owner_id == owner))
            db.execute(delete(Privacy).where(Privacy.owner_id == owner))
            db.execute(delete(ResearchBinding).where(ResearchBinding.owner_id == owner))
            db.execute(delete(ResearchJob).where(ResearchJob.owner_id == owner))
            db.execute(delete(Snapshot).where(Snapshot.owner_id == owner))
            db.execute(delete(Receipt).where(Receipt.owner_id == owner))
            if run_ids:
                db.execute(delete(RunEvent).where(RunEvent.run_id.in_(run_ids)))
            if thread_ids:
                db.execute(delete(Message).where(Message.thread_id.in_(thread_ids)))
            db.execute(delete(Run).where(Run.owner_id == owner))
            db.execute(delete(Thread).where(Thread.owner_id == owner))
            if profile_ids:
                db.execute(delete(Revision).where(Revision.profile_id.in_(profile_ids)))
            db.execute(delete(Profile).where(Profile.owner_id == owner))
            db.execute(delete(Search).where(Search.owner_id == owner))
            db.execute(delete(LoginSession).where(LoginSession.owner_id == owner))
            db.execute(delete(PersonalAccess).where(PersonalAccess.owner_id == owner))
            db.execute(delete(Account).where(Account.id == owner))
            expired_guests_removed += 1

        expired_sessions_result = db.execute(
            delete(LoginSession).where(LoginSession.expires_at <= ts)
        )
        expired_sessions_removed = int(expired_sessions_result.rowcount or 0)

    return {
        "expired_guests_removed": expired_guests_removed,
        "expired_sessions_removed": expired_sessions_removed,
    }


def mount_access(app, sessions, settings, principal):
    limiter = SlidingWindowRateLimiter(
        max_requests=settings.auth_rate_limit_max,
        window_seconds=settings.auth_rate_limit_window_seconds,
        redis_url=settings.redis_url,
        audit_hook=lambda bucket, ip: record_security_event(
            sessions, "RATE_LIMIT_EXCEEDED", client_ip=ip, detail={"bucket": bucket}
        ),
    )
    app.state.auth_rate_limiter = limiter

    def issue_cookie(response, token):
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=SESSION_SECONDS,
            httponly=True,
            secure=settings.secure_cookie,
            samesite="strict",
        )

    def anonymous(request):
        if settings.demo_username:
            raise HTTPException(403, "Chế độ thử nghiệm riêng.")
        if authenticate(sessions, request.cookies.get(COOKIE_NAME)):
            raise HTTPException(409, "Hãy thoát phiên hiện tại trước.")

    def current(db, owner, request):
        # Recheck after locking so a reset cannot race an already authenticated write.
        account = lock_account(db, owner)
        key = token_hash(request.cookies[COOKIE_NAME])
        active = db.get(LoginSession, key)
        if (
            not account
            or not active
            or active.owner_id != owner
            or active.expires_at <= time.time()
        ):
            raise HTTPException(401)
        return account, key

    @app.post("/v1/auth/login")
    def sign_in(body: Credentials, request: Request, response: Response):
        limiter.enforce("login", request)
        handle = body.account
        if settings.demo_username is not None:
            handle = PRIMARY_DEMO_ACCOUNT if handle == settings.demo_username else None
        client_ip = request.client.host if request.client else None
        result = login(sessions, handle, body.password, client_ip=client_ip)
        if not result:
            raise HTTPException(401, "Tài khoản hoặc mật khẩu không đúng.")
        owner, token = result
        logout(sessions, request.cookies.get(COOKIE_NAME))
        issue_cookie(response, token)
        return describe(sessions, settings, owner)

    @app.post("/v1/auth/guest")
    def guest(request: Request, response: Response):
        limiter.enforce("guest", request)
        anonymous(request)
        owner = str(uuid4())
        with sessions.begin() as db:
            db.add(Account(id=owner, password_hash=hash_password(secrets.token_urlsafe(32))))
            db.flush()
            db.add(Privacy(owner_id=owner))
            db.add(PersonalAccess(owner_id=owner))
            token = new_session(db, owner)
        issue_cookie(response, token)
        return describe(sessions, settings, owner)

    @app.post("/v1/auth/register")
    def register(
        body: Registration, request: Request, response: Response, owner: str = Depends(principal)
    ):
        if settings.demo_username or body.account in DEMO_ACCOUNTS:
            raise HTTPException(409, "Tên tài khoản không khả dụng.")
        digest = hash_password(body.password)
        try:
            with sessions.begin() as db:
                account, _ = current(db, owner, request)
                access = db.get(PersonalAccess, owner)
                if not access or access.username is not None:
                    raise HTTPException(403)
                access.username = body.account
                account.password_hash = digest
                code = issue_code(access)
                db.execute(delete(LoginSession).where(LoginSession.owner_id == owner))
                token = new_session(db, owner)
        except IntegrityError as error:
            raise HTTPException(409, "Tên tài khoản không khả dụng.") from error
        issue_cookie(response, token)
        return {"recovery_code": code, "session": describe(sessions, settings, owner)}

    @app.post("/v1/auth/recovery-code")
    def regenerate(body: Confirmation, request: Request, owner: str = Depends(principal)):
        client_ip = request.client.host if request.client else None
        denied_detail: dict | None = None
        with sessions.begin() as db:
            account, _ = current(db, owner, request)
            access = db.get(PersonalAccess, owner)
            if (
                not access
                or not access.username
                or not password_matches(body.password, account.password_hash)
            ):
                denied_detail = {"has_personal_access": bool(access and access.username)}
            else:
                return {"recovery_code": issue_code(access)}
        record_security_event(
            sessions,
            "AUTH_RECOVERY_CODE_DENIED",
            actor_id=owner,
            client_ip=client_ip,
            detail=denied_detail,
        )
        raise HTTPException(403)

    @app.post("/v1/auth/recover")
    def recover(body: Recovery, request: Request):
        limiter.enforce("recover", request)
        anonymous(request)
        client_ip = request.client.host if request.client else None
        failed_actor: str | None = None
        failed_known = False
        succeeded = False
        with sessions.begin() as db:
            owner = db.scalar(
                select(PersonalAccess.owner_id).where(PersonalAccess.username == body.account)
            )
            account = lock_account(db, owner) if owner else None
            # Consuming a code and invalidating sessions are one conditional write.
            if (
                not account
                or db.execute(
                    update(PersonalAccess)
                    .where(
                        PersonalAccess.owner_id == owner,
                        PersonalAccess.recovery_hash == token_hash(body.code),
                    )
                    .values(recovery_hash=None)
                ).rowcount
                != 1
            ):
                failed_actor = owner
                failed_known = bool(account)
            else:
                account.password_hash = hash_password(body.password)
                db.execute(delete(LoginSession).where(LoginSession.owner_id == owner))
                succeeded = True
        if not succeeded:
            record_security_event(
                sessions,
                "AUTH_RECOVERY_FAILED",
                actor_id=failed_actor,
                client_ip=client_ip,
                detail={"known_account": failed_known},
            )
            raise HTTPException(400, "Tên tài khoản hoặc mã khôi phục không đúng.")
        return {"status": "SUCCESS"}

    @app.get("/v1/auth/sessions")
    def active_sessions(request: Request, owner: str = Depends(principal)):
        with sessions() as db:
            key = token_hash(request.cookies[COOKIE_NAME])
            rows = db.scalars(
                select(LoginSession)
                .where(LoginSession.owner_id == owner, LoginSession.expires_at > time.time())
                .order_by(LoginSession.expires_at.desc())
            )
            return {
                "sessions": [
                    {
                        "id": token_hash(s.token_hash),
                        "current": s.token_hash == key,
                        "expires_at": s.expires_at,
                    }
                    for s in rows
                ]
            }

    @app.delete("/v1/auth/sessions/{reference}")
    def revoke(reference: str, request: Request, owner: str = Depends(principal)):
        with sessions.begin() as db:
            _, key = current(db, owner, request)
            rows = db.scalars(
                select(LoginSession).where(
                    LoginSession.owner_id == owner, LoginSession.token_hash != key
                )
            )
            for row in rows:
                if reference == "others" or token_hash(row.token_hash) == reference:
                    db.delete(row)
        return {"status": "SUCCESS"}
