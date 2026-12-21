"""Personal API tokens for the public /v1 API. Only the hash is stored."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import ApiToken, User

TOKEN_PREFIX = "af_"


def issue_token(db: Session, user: User, name: str) -> tuple[ApiToken, str]:
    secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(
        user_id=user.id,
        name=name.strip(),
        token_prefix=secret[:11],
        token_hash=_hash(secret),
    )
    db.add(row)
    db.flush()
    return row, secret


def list_tokens(db: Session, user: User) -> list[ApiToken]:
    return list(
        db.scalars(
            select(ApiToken)
            .where(ApiToken.user_id == user.id, ApiToken.revoked_at.is_(None))
            .order_by(ApiToken.created_at.desc())
        )
    )


def revoke_token(db: Session, user: User, token_id: str) -> bool:
    row = db.get(ApiToken, token_id)
    if row is None or row.user_id != user.id or row.revoked_at is not None:
        return False
    row.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return True


def user_for_api_token(db: Session, raw: str | None) -> User | None:
    if not raw or not raw.startswith(TOKEN_PREFIX):
        return None
    row = db.scalar(select(ApiToken).where(ApiToken.token_hash == _hash(raw), ApiToken.revoked_at.is_(None)))
    if row is None:
        return None
    row.last_used_at = datetime.now(timezone.utc)
    db.flush()
    return db.get(User, row.user_id)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
