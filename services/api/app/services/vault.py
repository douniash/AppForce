"""Named secrets in the Windows credential store. Values are never listed."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import SecretRef
from app.services.secrets import delete_secret, has_secret, set_secret

NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def list_vault(db: Session) -> list[dict]:
    rows = db.scalars(select(SecretRef).order_by(SecretRef.name)).all()
    return [
        {
            "name": row.name,
            "scope": row.scope,
            "backend": row.backend,
            "set": has_secret(_store_name(row.name)),
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in rows
    ]


def put_vault(db: Session, name: str, value: str, scope: str = "vault") -> dict:
    if not NAME_RE.match(name):
        raise ValueError("Secret name may use letters, numbers, dot, dash, and underscore")
    if not value:
        raise ValueError("Secret value is required")
    set_secret(_store_name(name), value)
    row = db.scalar(select(SecretRef).where(SecretRef.name == name))
    if row is None:
        row = SecretRef(name=name, scope=scope, backend="keyring")
        db.add(row)
    else:
        row.scope = scope
        row.updated_at = datetime.now(timezone.utc)
    db.flush()
    return {"name": name, "scope": row.scope, "set": True}


def delete_vault(db: Session, name: str) -> bool:
    row = db.scalar(select(SecretRef).where(SecretRef.name == name))
    if row is None:
        return False
    delete_secret(_store_name(name))
    db.delete(row)
    db.flush()
    return True


def _store_name(name: str) -> str:
    if name in {"anthropic_api_key", "openai_api_key", "github_token"}:
        return name
    return f"vault:{name}"
