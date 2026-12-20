"""Run the same small eval prompt on two models. Does not change the default model."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models.tables import EvalRun
from app.services import gateway
from app.services.cost import estimate_cost_eur

_PROMPT = 'Return only JSON: {"answer": 4}. No markdown.'


def run_benchmark(db: Session, models: list[str] | None = None) -> dict:
    chosen = models or [settings.coder_model, settings.cheap_model]
    if len(chosen) != 2 or chosen[0] == chosen[1]:
        raise ValueError("Choose two different models")
    results = [_run_one(model) for model in chosen]
    row = EvalRun(
        case_key="EV-BENCH-01",
        status="passed" if all(item["passed"] for item in results) else "failed",
        cost_eur=sum(item["cost_eur"] for item in results),
        detail=json.dumps({"models": results, "default_unchanged": True}),
        finished_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "case_key": row.case_key,
        "status": row.status,
        "cost_eur": float(row.cost_eur),
        "models": results,
        "default_unchanged": True,
    }


def _run_one(model: str) -> dict:
    usage: dict = {}
    try:
        raw = asyncio.run(
            gateway.complete_anthropic(
                model_class="cheap",
                model=model,
                system="Answer with JSON only.",
                messages=[{"role": "user", "content": _PROMPT}],
                max_tokens=64,
                usage_out=usage,
            )
        )
        passed = _answer_ok(raw)
        detail = raw[:300]
    except gateway.GatewayError as exc:
        passed = False
        detail = exc.message
    cost = 0.0
    if usage.get("model"):
        cost = float(
            estimate_cost_eur(
                model=str(usage["model"]),
                input_tokens=int(usage.get("input_tokens", 0)),
                output_tokens=int(usage.get("output_tokens", 0)),
                cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
                cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
            )
        )
    return {"model": model, "passed": passed, "cost_eur": cost, "detail": detail}


def _answer_ok(raw: str) -> bool:
    text = raw.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return '"answer": 4' in text or '"answer":4' in text
    return isinstance(data, dict) and data.get("answer") == 4
