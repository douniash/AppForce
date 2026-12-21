from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.services.channels import deliver_notification
from app.models.tables import (
    AgentDefinition,
    CostReservation,
    Notification,
    Project,
    Task,
    UsageRecord,
    User,
)


class CostLimitExceeded(ValueError):
    """The task spent its reserved amount and must stop."""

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
    db.flush()
    if task_id:
        from app.services.timeline import record_tool_call

        record_tool_call(
            db,
            task_id=task_id,
            tool_name="model",
            request=f"{agent_key or 'agent'} {model}",
            result=(
                f"input_tokens={input_tokens} output_tokens={output_tokens} "
                f"cache_read={cache_read_tokens} cache_write={cache_write_tokens} "
                f"cost_eur={cost_eur}"
            ),
            exit_code=0,
        )
    if task_id:
        task = db.get(Task, task_id)
        if task:
            task.actual_eur = float(task.actual_eur or 0) + cost_eur
            reserved = float(task.reserved_eur or 0)
            if reserved > 0 and float(task.actual_eur) >= reserved:
                if project_id:
                    note_budget_thresholds(db, project_id)
                raise CostLimitExceeded(
                    f"Task reached its reserved cost of EUR {reserved:.4f}"
                )
    if project_id:
        note_budget_thresholds(db, project_id)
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


def _money(value: object) -> float:
    return round(float(value or 0), 6)


def held_eur(db: Session, project_id: str) -> float:
    value = db.scalar(
        select(func.coalesce(func.sum(CostReservation.amount_eur), 0)).where(
            CostReservation.project_id == project_id,
            CostReservation.status == "held",
        )
    )
    return _money(value)


def committed_eur(db: Session, project_id: str) -> float:
    value = db.scalar(
        select(func.coalesce(func.sum(CostReservation.amount_eur), 0)).where(
            CostReservation.project_id == project_id,
            CostReservation.status == "committed",
        )
    )
    return _money(value)


def limit_state(actual_eur: float, budget_eur: float) -> str:
    if budget_eur <= 0:
        return "ok"
    percent = (actual_eur / budget_eur) * 100
    if actual_eur >= budget_eur or percent >= 100:
        return "exceeded"
    if percent >= 80:
        return "approaching"
    if percent >= 50:
        return "notice"
    return "ok"


def project_budget_snapshot(db: Session, project: Project) -> dict[str, float | str]:
    totals = project_cost_totals(db, project.id)
    budget = float(project.budget_eur)
    actual = totals["cost_actual_eur"]
    reserved = held_eur(db, project.id)
    remaining = max(0.0, budget - actual - reserved)
    percent = round((actual / budget) * 100, 1) if budget > 0 else 0.0
    return {
        "budget_eur": budget,
        "reserved_eur": reserved,
        "actual_eur": actual,
        "actual_month_eur": totals["cost_month_eur"],
        "remaining_eur": remaining,
        "percent_of_budget": percent,
        "limit_state": limit_state(actual, budget),
    }


def _owner_id(db: Session) -> str | None:
    user = db.scalar(select(User).order_by(User.created_at.asc()).limit(1))
    return user.id if user else None


def notify_once(
    db: Session,
    *,
    project_id: str | None,
    type: str,
    title: str,
    body: str,
) -> None:
    existing = db.scalar(
        select(Notification.id).where(
            Notification.project_id == project_id,
            Notification.type == type,
        )
    )
    if existing:
        return
    user_id = _owner_id(db)
    if not user_id:
        return
    db.add(
        Notification(
            user_id=user_id,
            project_id=project_id,
            type=type,
            title=title,
            body=body,
        )
    )
    db.flush()
    deliver_notification(db, title=title, body=body, type=type, project_id=project_id)


def note_budget_thresholds(db: Session, project_id: str) -> None:
    project = db.get(Project, project_id)
    if not project:
        return
    snap = project_budget_snapshot(db, project)
    percent = float(snap["percent_of_budget"])
    if percent >= 50:
        notify_once(
            db,
            project_id=project_id,
            type="budget.50",
            title="Budget reached 50%",
            body=f"{project.name} has used {percent:.1f}% of its EUR {float(project.budget_eur):.2f} budget.",
        )
    if percent >= 80:
        notify_once(
            db,
            project_id=project_id,
            type="budget.80",
            title="Approaching limit",
            body=f"{project.name} has used {percent:.1f}% of its budget.",
        )
    if percent >= 100 or float(snap["actual_eur"]) >= float(project.budget_eur):
        notify_once(
            db,
            project_id=project_id,
            type="budget.100",
            title="Limit exceeded",
            body=f"{project.name} reached its budget. New tasks stay paused until the budget is raised.",
        )
    month = platform_cost_month(db)
    if month >= settings.monthly_platform_warn_eur:
        notify_once(
            db,
            project_id=None,
            type="platform.month_100",
            title="Platform monthly cost warning",
            body=f"AI cost this month is EUR {month:.2f}. The warning threshold is EUR {settings.monthly_platform_warn_eur:.2f}.",
        )


def reserve_task(db: Session, project: Project, task: Task) -> bool:
    """Hold the agent max cost before the task runs. False means the task must pause."""
    db.flush()
    db.scalar(select(Project).where(Project.id == project.id).with_for_update())
    held = db.scalar(
        select(CostReservation).where(
            CostReservation.task_id == task.id,
            CostReservation.status == "held",
        )
    )
    if held:
        task.reserved_eur = float(held.amount_eur)
        return True

    agent = db.get(AgentDefinition, task.agent_key)
    estimate = float(agent.max_cost_eur_per_task) if agent else 0.0
    snap = project_budget_snapshot(db, project)
    actual = float(snap["actual_eur"])
    reserved = float(snap["reserved_eur"])
    budget = float(project.budget_eur)
    note_budget_thresholds(db, project.id)
    if actual >= budget or actual + reserved + estimate > budget:
        notify_once(
            db,
            project_id=project.id,
            type=f"budget.paused.{task.id}",
            title="Task paused for budget",
            body=(
                f"{task.key} needs EUR {estimate:.2f} reserved. "
                f"Remaining budget is EUR {max(0.0, budget - actual - reserved):.2f}."
            ),
        )
        task.last_error = (
            f"budget_paused: needs EUR {estimate:.2f}, remaining EUR {max(0.0, budget - actual - reserved):.2f}"
        )
        return False

    db.add(
        CostReservation(
            project_id=project.id,
            task_id=task.id,
            amount_eur=estimate,
            status="held",
        )
    )
    task.reserved_eur = estimate
    db.flush()
    return True


def settle_task(db: Session, task: Task) -> None:
    """Commit the actual spend and release the unused hold."""
    db.flush()
    held = db.scalar(
        select(CostReservation).where(
            CostReservation.task_id == task.id,
            CostReservation.status == "held",
        )
    )
    if not held:
        return
    actual = _money(task.actual_eur)
    reserved = _money(held.amount_eur)
    committed = min(actual, reserved) if reserved > 0 else actual
    held.status = "committed"
    held.amount_eur = committed
    leftover = round(reserved - committed, 6)
    if leftover > 0:
        db.add(
            CostReservation(
                project_id=held.project_id,
                task_id=task.id,
                amount_eur=leftover,
                status="released",
            )
        )
    db.flush()


def resume_budget_paused_tasks(db: Session, project_id: str) -> int:
    from app.models.tables import WorkflowRun
    from app.services.factory import enqueue_execute_task

    tasks = db.scalars(
        select(Task).where(
            Task.status == "paused",
            Task.last_error.like("budget_paused:%"),
        )
    ).all()
    resumed = 0
    for task in tasks:
        run = db.get(WorkflowRun, task.run_id)
        if not run or run.project_id != project_id:
            continue
        task.status = "ready"
        task.last_error = None
        task.finished_at = None
        enqueue_execute_task(db, task)
        if run.status == "paused":
            run.status = "running"
            run.finished_at = None
        resumed += 1
    return resumed


def cost_breakdown(db: Session, project_id: str) -> dict[str, list[dict]]:
    agent_rows = db.execute(
        select(
            UsageRecord.agent_key,
            func.coalesce(func.sum(UsageRecord.cost_eur), 0),
            func.count(),
        )
        .where(UsageRecord.project_id == project_id)
        .group_by(UsageRecord.agent_key)
        .order_by(UsageRecord.agent_key)
    ).all()
    model_rows = db.execute(
        select(
            UsageRecord.model,
            func.coalesce(func.sum(UsageRecord.cost_eur), 0),
            func.count(),
        )
        .where(UsageRecord.project_id == project_id)
        .group_by(UsageRecord.model)
        .order_by(UsageRecord.model)
    ).all()
    return {
        "by_agent": [
            {"agent_key": key or "unknown", "cost_eur": _money(cost), "calls": int(calls)}
            for key, cost, calls in agent_rows
        ],
        "by_model": [
            {"model": model, "cost_eur": _money(cost), "calls": int(calls)}
            for model, cost, calls in model_rows
        ],
    }


def platform_cost_month(db: Session) -> float:
    month_start = month_start_utc()
    value = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.cost_eur), 0)).where(
            UsageRecord.created_at >= month_start
        )
    )
    return float(value or 0)