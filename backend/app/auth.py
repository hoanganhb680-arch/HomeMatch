import hashlib
import secrets
import time

from sqlalchemy import delete, select

from .db import Account, LoginSession, PersonalAccess, Privacy

COOKIE_NAME = "homematch_session"
SESSION_SECONDS = 12 * 60 * 60
PRIMARY_DEMO_ACCOUNT = "an"
DEMO_ACCOUNTS = (PRIMARY_DEMO_ACCOUNT, "binh")
DUMMY_PASSWORD_HASH = f"{'00' * 16}:{'0' * 128}"


def password_digest(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{password_digest(password, salt)}"


def password_matches(password: str, password_hash: str) -> bool:
    salt, digest = password_hash.split(":")
    return secrets.compare_digest(digest, password_digest(password, bytes.fromhex(salt)))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def seed(sessions, password: str, *, rotate_primary: bool = False) -> None:
    with sessions.begin() as db:
        for handle in DEMO_ACCOUNTS:
            account = db.get(Account, handle, with_for_update=True)
            if account is None:
                db.add(Account(id=handle, password_hash=hash_password(password)))
                db.flush()
                db.add(Privacy(owner_id=handle))
            elif (
                rotate_primary
                and handle == PRIMARY_DEMO_ACCOUNT
                and not password_matches(password, account.password_hash)
            ):
                account.password_hash = hash_password(password)
                db.execute(delete(LoginSession).where(LoginSession.owner_id == handle))


def new_session(db, owner):
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=token_hash(token), owner_id=owner, expires_at=time.time() + SESSION_SECONDS
        )
    )
    return token


def login(sessions, handle: str | None, password: str) -> tuple[str, str] | None:
    with sessions.begin() as db:
        owner = handle
        if handle and handle not in DEMO_ACCOUNTS:
            owner = db.scalar(
                select(PersonalAccess.owner_id).where(PersonalAccess.username == handle.lower())
            )
        account = db.get(Account, owner, with_for_update=True) if owner else None
        ok = password_matches(password, account.password_hash if account else DUMMY_PASSWORD_HASH)
        if account is None or not ok:
            return None
        return account.id, new_session(db, account.id)


def authenticate(sessions, token: str | None) -> str | None:
    if token and len(token) <= 64:
        with sessions() as db:
            session = db.get(LoginSession, token_hash(token))
            if session and session.expires_at > time.time():
                return session.owner_id
    return None


def logout(sessions, token: str | None) -> None:
    if token:
        with sessions.begin() as db:
            session = db.get(LoginSession, token_hash(token))
            if session:
                db.delete(session)
