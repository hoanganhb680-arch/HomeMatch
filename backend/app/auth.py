import hashlib
import secrets
import time

from .db import Account, LoginSession, Privacy

COOKIE_NAME = "homematch_session"
SESSION_SECONDS = 12 * 60 * 60
DEMO_ACCOUNTS = ("an", "binh")


def password_digest(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{password_digest(password, salt)}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def seed(sessions, password: str) -> None:
    with sessions.begin() as db:
        for handle in DEMO_ACCOUNTS:
            if db.get(Account, handle) is None:
                db.add(Account(id=handle, password_hash=hash_password(password)))
                db.flush()
                db.add(Privacy(owner_id=handle))


def login(sessions, handle: str, password: str) -> str | None:
    with sessions.begin() as db:
        account = db.get(Account, handle)
        salt, stored = account.password_hash.split(":") if account else ("00" * 16, "0" * 128)
        ok = secrets.compare_digest(stored, password_digest(password, bytes.fromhex(salt)))
        if account is None or not ok:
            return None
        token = secrets.token_urlsafe(32)
        db.add(
            LoginSession(
                token_hash=token_hash(token),
                owner_id=handle,
                expires_at=time.time() + SESSION_SECONDS,
            )
        )
        return token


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
