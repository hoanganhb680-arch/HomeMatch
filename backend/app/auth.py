"""OWASP ASVS 5.0 authentication, Argon2id password hashing, rehash, and immutable security audit."""

import hashlib
import logging
import re
import secrets
import time

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import Account, LoginSession, PersonalAccess, Privacy, SecurityAuditLog

_audit_logger = logging.getLogger("homematch.security_audit")

_SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "secret",
    "token",
    "cookie",
    "recovery",
    "authorization",
    "api_key",
)


def hash_client_ip(client_ip: str | None) -> str | None:
    if not client_ip:
        return None
    cleaned = client_ip.strip()
    if not cleaned:
        return None
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:32]


def _sanitize_audit_detail(detail: dict | None) -> dict:
    if not detail:
        return {}
    clean: dict = {}
    for key, value in detail.items():
        low = str(key).casefold()
        if any(frag in low for frag in _SENSITIVE_KEY_FRAGMENTS):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[str(key)] = value[:240] if isinstance(value, str) else value
        elif isinstance(value, list):
            clean[str(key)] = [str(item)[:120] for item in value[:10]]
        elif isinstance(value, dict):
            clean[str(key)] = _sanitize_audit_detail(value)
    return clean


def record_security_event(
    target,
    event_type: str,
    *,
    actor_id: str | None = None,
    client_ip: str | None = None,
    detail: dict | None = None,
) -> None:
    """Persist an immutable security audit entry inside an existing Session or new transaction."""
    row = SecurityAuditLog(
        event_type=event_type[:64],
        actor_id=actor_id[:64] if actor_id else None,
        ip_hash=hash_client_ip(client_ip),
        detail=_sanitize_audit_detail(detail),
        created_at=time.time(),
    )
    try:
        if isinstance(target, Session):
            target.add(row)
        else:
            with target.begin() as db:
                db.add(row)
    except Exception:
        _audit_logger.warning(
            "Failed to persist security audit event %s", event_type, exc_info=True
        )


COOKIE_NAME = "homematch_session"
SESSION_SECONDS = 12 * 60 * 60
PRIMARY_DEMO_ACCOUNT = "an"
DEMO_ACCOUNTS = (PRIMARY_DEMO_ACCOUNT, "binh")

# OWASP ASVS 5.0 / Password Storage Cheat Sheet baseline for Argon2id (64 MiB, t=3, p=1).
_ARGON2 = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)
DUMMY_PASSWORD_HASH = _ARGON2.hash("homematch-dummy-timing-sentinel-2026")

_COMMON_WEAK_STEMS = frozenset(
    {
        "password",
        "passphrase",
        "homematch",
        "homematchdemo",
        "qwerty",
        "qwertyuiop",
        "qwertyuiopasdfg",
        "qwertyuiopasdfghjkl",
        "asdfgh",
        "asdfghjkl",
        "zxcvbn",
        "zxcvbnm",
        "admin",
        "administrator",
        "welcome",
        "letmein",
        "iloveyou",
        "anhyeuem",
        "emyeuanh",
        "matkhau",
        "khongcomatkhau",
        "vietnam",
        "hanoi",
        "saigon",
        "hochiminh",
        "thuetro",
        "phongtro",
        "abc",
        "abcd",
        "abcdef",
        "abcdefg",
        "abcdefgh",
        "abcdefghij",
        "abcdefghijklmno",
        "test",
        "testing",
        "default",
        "changeme",
        "root",
        "guest",
        "user",
        "login",
    }
)

_KEYBOARD_ROWS = (
    "01234567890",
    "98765432109",
    "abcdefghijklmnopqrstuvwxyz",
    "zyxwvutsrqponmlkjihgfedcba",
    "qwertyuiopasdfghjklzxcvbnm",
    "mnbvcxzlkjhgfdsapoiuytrewq",
)


def _legacy_scrypt_digest(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def hash_password(password: str) -> str:
    return _ARGON2.hash(password)


def needs_rehash(password_hash: str) -> bool:
    if not password_hash.startswith("$argon2id$"):
        return True
    try:
        return _ARGON2.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def password_matches(password: str, password_hash: str) -> bool:
    if password_hash.startswith("$argon2id$"):
        try:
            return bool(_ARGON2.verify(password_hash, password))
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    if ":" not in password_hash:
        return False
    salt_hex, digest = password_hash.split(":", 1)
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    return secrets.compare_digest(digest, _legacy_scrypt_digest(password, salt))


def _is_mostly_sequential(text: str) -> bool:
    low = text.casefold()
    if len(low) < 8:
        return False
    run_chars = 0
    for i in range(len(low) - 2):
        tri = low[i : i + 3]
        if any(tri in row for row in _KEYBOARD_ROWS):
            run_chars += 1
    return (run_chars / max(1, len(low) - 2)) >= 0.65


def check_password_strength(password: str, *, username: str | None = None) -> str | None:
    """Return a Vietnamese rejection message if the password violates OWASP ASVS 5.0 6.2.4/6.2.12."""
    low = password.casefold().strip()
    if len(set(low)) < 4:
        return "Mật khẩu quá đơn giản (quá ít ký tự khác nhau). Hãy chọn cụm từ mạnh hơn."
    if _is_mostly_sequential(low):
        return "Mật khẩu chứa chuỗi số hoặc phím liên tiếp dễ đoán. Hãy chọn cụm từ tự nhiên hơn."
    alpha_only = re.sub(r"[^a-z]+", "", low)
    alnum_only = re.sub(r"[^a-z0-9]+", "", low)
    if alnum_only in _COMMON_WEAK_STEMS or (alpha_only and alpha_only in _COMMON_WEAK_STEMS):
        return "Mật khẩu nằm trong danh sách dễ đoán hoặc đã bị lộ. Hãy chọn mật khẩu khác."
    if username:
        user_clean = username.casefold().strip()
        if len(user_clean) >= 3 and user_clean in low:
            return "Mật khẩu không được chứa tên tài khoản của bạn."
    return None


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


def login(
    sessions, handle: str | None, password: str, *, client_ip: str | None = None
) -> tuple[str, str] | None:
    with sessions.begin() as db:
        owner = handle
        if handle and handle not in DEMO_ACCOUNTS:
            owner = db.scalar(
                select(PersonalAccess.owner_id).where(PersonalAccess.username == handle.lower())
            )
        account = db.get(Account, owner, with_for_update=True) if owner else None
        ok = password_matches(password, account.password_hash if account else DUMMY_PASSWORD_HASH)
        if account is None or not ok:
            record_security_event(
                db,
                "AUTH_LOGIN_FAILED",
                actor_id=account.id if account else None,
                client_ip=client_ip,
                detail={"known_account": account is not None},
            )
            return None
        if needs_rehash(account.password_hash):
            account.password_hash = hash_password(password)
            record_security_event(
                db,
                "AUTH_REHASHED_ARGON2ID",
                actor_id=account.id,
                client_ip=client_ip,
                detail={"from_legacy": True},
            )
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
