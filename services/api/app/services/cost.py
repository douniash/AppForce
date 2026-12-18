from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.tables import UsageRecord

# USD per 1M tokens (input, output) — MVP estimates when model_prices table is empty
_DEFAULT_MTOK_USD: dict[str, tuple[float, float]] = {
    "claude-opus": (15.0, 75.0),
    "claude-sonnet": (3.0, 15.0),
    "claude-haiku": (0.8, 4.0),
}


def _price_for_model(model: str) -> tuple[float, float]:
    lower = model.lower()
    for prefix, prices in _DEFAULT_MTOK_USD.items():
        if prefix.replace("claude-", "") in lower or prefix in lower:
            return prices
    if "opus" in lower:
        return _DEFAULT_MTOK_USD["claude-opus"]
    if "haiku" in lower:
        return _DEFAULT_MTOK_USD["claude-haiku"]
    return _DEFAULT_MTOK_USD["claude-sonnet"]


def estimate_cost_eur(
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    in_m, out_m = _price_for_model(model)
    usd = (
        (input_tokens / 1_000_000) * in_m
        + (output_tokens / 1_000_000) * out_m
        + (cache_read_tokens / 1_000_000) * (in_m * 0.1)
        + (cache_write_tokens / 1_000_000) * (in_m * 1.25)
    )
    return round(usd * settings.usd_to_eur, 6)


def record_usage(
    db: Session,
    *,
    project_id: str | None,
    model: str,
    input_tokens: int,
    output_tokens: int,
    agent_key: str | None = None,
    task_id: str | None = None,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> UsageRecord:
    cost_eur = estimate_cost_eur(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
    )
    row = UsageRecord(
        project_id=project_id,
        task_id=task_id,
        provider="anthropic",
        model=model,
        agent_key=agent_key,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        cost_eur=cost_eur,
        usd_to_eur=settings.usd_to_eur,
    )
    db.add(row)
    return row


def month_start_utc() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def project_cost_totals(db: Session, project_id: str) -> dict[str, float]:
    month_start = month_start_utc()
    actual_all = (
        db.scalar(
            select(func.coalesce(func.sum(UsageRecord.cost_eur), 0)).where(
                UsageRecord.project_id == project_id
            )
        )
        or 0
    )
    actual_month = (
        db.scalar(
            select(func.coalesce(func.sum(UsageRecord.cost_eur), 0)).where(
                UsageRecord.project_id == project_id,
                UsageRecord.created_at >= month_start,
            )
        )
        or 0
    )
    return {
        "cost_actual_eur": float(actual_all),
        "cost_month_eur": float(actual_month),
    }


def platform_cost_month(db: Session) -> float:
    month_start = month_start_utc()
    value = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.cost_eur), 0)).where(
            UsageRecord.created_at >= month_start
        )
    )
    return float(value or 0)