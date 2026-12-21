"""Local password login with optional TOTP two-factor auth."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.tables import AuthChallenge, AuthRecoveryCode, AuthSession, User
from app.services.totp import generate_secret, otpauth_uri, verify_totp

COOKIE_NAME = "appforge_session"
CHALLENGE_COOKIE = "appforge_2fa"
SESSION_DAYS = 7
CHALLENGE_MINUTES = 5
MIN_PASSWORD_LENGTH = 10
RECOVERY_CODE_COUNT = 8
_PBKDF2_ROUNDS = 200_000


class AuthError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ROUNDS).hex()
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, rounds, salt, digest = stored.split("$", 3)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(rounds)).hex()
    return hmac.compare_digest(check, digest)


def owner_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == settings.owner_email))
    if user is None:
        raise AuthError("not_ready", "Owner user is not seeded")
    return user


def setup_required(db: Session) -> bool:
    user = owner_user(db)
    return not user.password_hash


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError("weak_password", f"Password must be at least {MIN_PASSWORD_LENGTH} characters")


def setup_owner_password(db: Session, password: str) -> User:
    validate_password(password)
    user = owner_user(db)
    if user.password_hash:
        raise AuthError("already_setup", "Password is already set. Sign in instead.")
    user.password_hash = hash_password(password)
    db.flush()
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise AuthError("invalid_credentials", "Email or password is incorrect")
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise AuthError("invalid_credentials", "Current password is incorrect")
    validate_password(new_password)
    user.password_hash = hash_password(new_password)
    db.flush()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS),
        )
    )
    db.flush()
    return token


def user_for_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    row = db.scalar(select(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
    if row is None:
        return None
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        db.delete(row)
        db.flush()
        return None
    return db.get(User, row.user_id)


def revoke_token(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.scalar(select(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
    if row is not None:
        db.delete(row)
        db.flush()


def create_challenge(db: Session, user: User) -> str:
    db.execute(delete(AuthChallenge).where(AuthChallenge.user_id == user.id))
    token = secrets.token_urlsafe(32)
    db.add(
        AuthChallenge(
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=CHALLENGE_MINUTES),
        )
    )
    db.flush()
    return token


def user_for_challenge(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    row = db.scalar(select(AuthChallenge).where(AuthChallenge.token_hash == _token_hash(token)))
    if row is None:
        return None
    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        db.delete(row)
        db.flush()
        return None
    return db.get(User, row.user_id)


def revoke_challenge(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.scalar(select(AuthChallenge).where(AuthChallenge.token_hash == _token_hash(token)))
    if row is not None:
        db.delete(row)
        db.flush()


def start_totp_setup(db: Session, user: User) -> dict[str, str]:
    secret = generate_secret()
    user.totp_pending_secret = secret
    db.flush()
    return {"secret": secret, "otpauth_uri": otpauth_uri(user.email, secret)}


def cancel_totp_setup(db: Session, user: User) -> None:
    user.totp_pending_secret = None
    db.flush()


def enable_totp(db: Session, user: User, code: str) -> list[str]:
    if not user.totp_pending_secret:
        raise AuthError("setup_required", "Start two-factor setup before confirming a code")
    if not verify_totp(user.totp_pending_secret, code):
        raise AuthError("invalid_code", "The authenticator code is incorrect")
    user.totp_secret = user.totp_pending_secret
    user.totp_pending_secret = None
    user.totp_enabled = True
    codes = _replace_recovery_codes(db, user)
    db.flush()
    return codes


def disable_totp(db: Session, user: User, password: str, code: str) -> None:
    if not user.totp_enabled:
        raise AuthError("not_enabled", "Two-factor authentication is not enabled")
    if not verify_password(password, user.password_hash):
        raise AuthError("invalid_credentials", "Current password is incorrect")
    if not _consume_second_factor(db, user, code):
        raise AuthError("invalid_code", "The authenticator or recovery code is incorrect")
    user.totp_enabled = False
    user.totp_secret = None
    user.totp_pending_secret = None
    db.execute(delete(AuthRecoveryCode).where(AuthRecoveryCode.user_id == user.id))
    db.flush()


def complete_challenge(db: Session, user: User, code: str) -> None:
    if not user.totp_enabled:
        raise AuthError("not_enabled", "Two-factor authentication is not enabled")
    if not _consume_second_factor(db, user, code):
        raise AuthError("invalid_code", "The authenticator or recovery code is incorrect")
    db.flush()


def two_factor_status(user: User) -> dict[str, bool]:
    return {
        "enabled": bool(user.totp_enabled),
        "pending": bool(user.totp_pending_secret),
    }


def _consume_second_factor(db: Session, user: User, code: str) -> bool:
    if verify_totp(user.totp_secret, code):
        return True
    return _consume_recovery_code(db, user, code)


def _replace_recovery_codes(db: Session, user: User) -> list[str]:
    db.execute(delete(AuthRecoveryCode).where(AuthRecoveryCode.user_id == user.id))
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    for code in codes:
        db.add(AuthRecoveryCode(user_id=user.id, code_hash=_token_hash(_normalize_recovery(code))))
    return codes


def _consume_recovery_code(db: Session, user: User, code: str) -> bool:
    normalized = _normalize_recovery(code)
    if not normalized:
        return False
    row = db.scalar(
        select(AuthRecoveryCode).where(
            AuthRecoveryCode.user_id == user.id,
            AuthRecoveryCode.code_hash == _token_hash(normalized),
            AuthRecoveryCode.used_at.is_(None),
        )
    )
    if row is None:
        return False
    row.used_at = datetime.now(timezone.utc)
    db.flush()
    return True


def _new_recovery_code() -> str:
    raw = secrets.token_hex(4)
    return f"{raw[:4]}-{raw[4:]}"


def _normalize_recovery(code: str) -> str:
    return "".join(ch for ch in code.strip().lower() if ch.isalnum())


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
