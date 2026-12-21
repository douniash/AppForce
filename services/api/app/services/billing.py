"""Local billing from recorded AI usage. No payment processor is connected."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import BillingInvoice, BillingInvoiceLine, Project, UsageRecord


def month_usage(db: Session, period: str | None = None) -> dict:
    period = period or datetime.now(timezone.utc).strftime("%Y-%m")
    rows = db.execute(
        select(UsageRecord.project_id, func.coalesce(func.sum(UsageRecord.cost_eur), 0))
        .where(func.to_char(UsageRecord.created_at, "YYYY-MM") == period)
        .group_by(UsageRecord.project_id)
    ).all()
    lines = []
    total = 0.0
    for project_id, amount in rows:
        value = float(amount or 0)
        total += value
        project = db.get(Project, project_id) if project_id else None
        lines.append(
            {
                "description": project.name if project else "Platform usage",
                "amount_eur": round(value, 4),
            }
        )
    return {"period": period, "amount_eur": round(total, 4), "lines": lines, "plan": "local"}


def generate_invoice(db: Session, period: str | None = None) -> BillingInvoice:
    usage = month_usage(db, period)
    existing = db.scalar(select(BillingInvoice).where(BillingInvoice.period == usage["period"]))
    if existing is not None:
        return existing
    invoice = BillingInvoice(period=usage["period"], status="draft", amount_eur=usage["amount_eur"])
    db.add(invoice)
    db.flush()
    for line in usage["lines"] or [{"description": "No recorded AI usage", "amount_eur": 0}]:
        db.add(BillingInvoiceLine(invoice_id=invoice.id, description=line["description"], amount_eur=line["amount_eur"]))
    db.flush()
    return invoice


def list_invoices(db: Session) -> list[BillingInvoice]:
    return list(
        db.scalars(select(BillingInvoice).options(selectinload(BillingInvoice.lines)).order_by(BillingInvoice.period.desc()))
    )


def set_invoice_status(db: Session, invoice_id: str, status: str) -> BillingInvoice | None:
    invoice = db.get(BillingInvoice, invoice_id)
    if invoice is None:
        return None
    now = datetime.now(timezone.utc)
    invoice.status = status
    if status == "issued":
        invoice.issued_at = now
    if status == "paid":
        invoice.paid_at = now
        if invoice.issued_at is None:
            invoice.issued_at = now
    db.flush()
    return invoice
