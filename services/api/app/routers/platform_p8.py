from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import BillingInvoice, BillingInvoiceLine, NotificationChannel
from app.schemas.common import error_dict
from app.services.billing import generate_invoice, list_invoices, month_usage, set_invoice_status
from app.services.channels import CHANNEL_KINDS, deliver_notification
from app.services.marketplace import catalog, install
from app.services.vault import delete_vault, list_vault, put_vault
from app.services.workflows import clone_template, list_templates, save_template

router = APIRouter(tags=["platform-p8"])


class ChannelIn(BaseModel):
    kind: str = Field(min_length=4, max_length=16)
    name: str = Field(min_length=1, max_length=80)
    target_url: str = Field(min_length=8, max_length=512)


class InvoicePeriodIn(BaseModel):
    period: str | None = Field(default=None, max_length=7)


class WorkflowCloneIn(BaseModel):
    source_key: str
    key: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=200)


class WorkflowSaveIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    definition: dict


class VaultPutIn(BaseModel):
    value: str = Field(min_length=1, max_length=4000)
    scope: str = Field(default="vault", max_length=64)


def _channel_out(row: NotificationChannel) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "name": row.name,
        "target_url": row.target_url,
        "enabled": row.enabled,
        "last_status": row.last_status,
        "last_error": row.last_error,
    }


def _invoice_out(db: Session, row: BillingInvoice) -> dict:
    lines = db.scalars(select(BillingInvoiceLine).where(BillingInvoiceLine.invoice_id == row.id)).all()
    return {
        "id": row.id,
        "period": row.period,
        "status": row.status,
        "amount_eur": float(row.amount_eur),
        "lines": [{"description": line.description, "amount_eur": float(line.amount_eur)} for line in lines],
    }


@router.get("/notification-channels")
def get_channels(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(NotificationChannel).order_by(NotificationChannel.created_at.desc())).all()
    return [_channel_out(row) for row in rows]


@router.post("/notification-channels", status_code=201)
def create_channel(body: ChannelIn, db: Session = Depends(get_db)) -> dict:
    if body.kind not in CHANNEL_KINDS:
        raise HTTPException(status_code=422, detail=error_dict("invalid_kind", "Kind must be webhook, slack, teams, or telegram"))
    if not body.target_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail=error_dict("invalid_url", "Channel URL must start with http:// or https://"))
    row = NotificationChannel(kind=body.kind, name=body.name, target_url=body.target_url, enabled=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _channel_out(row)


@router.post("/notification-channels/{channel_id}/test")
def test_channel(channel_id: str, db: Session = Depends(get_db)) -> dict:
    row = db.get(NotificationChannel, channel_id)
    if row is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Channel not found"))
    deliver_notification(
        db,
        title="AppForge test",
        body="External notification channel test.",
        type="channel.test",
        project_id=None,
        channel_id=channel_id,
    )
    db.commit()
    db.refresh(row)
    return _channel_out(row)


@router.delete("/notification-channels/{channel_id}")
def delete_channel(channel_id: str, db: Session = Depends(get_db)) -> dict:
    row = db.get(NotificationChannel, channel_id)
    if row is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Channel not found"))
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/billing")
def get_billing(db: Session = Depends(get_db)) -> dict:
    return {"usage": month_usage(db), "invoices": [_invoice_out(db, row) for row in list_invoices(db)]}


@router.post("/billing/invoices", status_code=201)
def create_invoice(body: InvoicePeriodIn, db: Session = Depends(get_db)) -> dict:
    invoice = generate_invoice(db, body.period)
    payload = _invoice_out(db, invoice)
    db.commit()
    return payload


@router.post("/billing/invoices/{invoice_id}/issue")
def issue_invoice(invoice_id: str, db: Session = Depends(get_db)) -> dict:
    invoice = set_invoice_status(db, invoice_id, "issued")
    if invoice is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Invoice not found"))
    payload = _invoice_out(db, invoice)
    db.commit()
    return payload


@router.post("/billing/invoices/{invoice_id}/paid")
def pay_invoice(invoice_id: str, db: Session = Depends(get_db)) -> dict:
    invoice = set_invoice_status(db, invoice_id, "paid")
    if invoice is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Invoice not found"))
    payload = _invoice_out(db, invoice)
    db.commit()
    return payload


@router.get("/marketplace")
def get_marketplace(db: Session = Depends(get_db)) -> list[dict]:
    return catalog(db)


@router.post("/marketplace/{catalog_key}/install")
def install_item(catalog_key: str, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        item = install(db, catalog_key, request.state.user.id)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=error_dict("install_failed", str(exc))) from exc
    return item


@router.get("/workflows")
def get_workflows(db: Session = Depends(get_db)) -> list[dict]:
    return list_templates(db)


@router.post("/workflows/clone", status_code=201)
def clone_workflow(body: WorkflowCloneIn, db: Session = Depends(get_db)) -> dict:
    try:
        row = clone_template(db, body.source_key, body.key, body.name)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=error_dict("clone_failed", str(exc))) from exc
    return row


@router.put("/workflows/{key}")
def save_workflow(key: str, body: WorkflowSaveIn, db: Session = Depends(get_db)) -> dict:
    try:
        row = save_template(db, key, body.name, body.definition)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=error_dict("save_failed", str(exc))) from exc
    return row


@router.get("/vault")
def get_vault(db: Session = Depends(get_db)) -> list[dict]:
    return list_vault(db)


@router.put("/vault/{name}")
def put_vault_secret(name: str, body: VaultPutIn, db: Session = Depends(get_db)) -> dict:
    try:
        row = put_vault(db, name, body.value, body.scope)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=error_dict("invalid_secret", str(exc))) from exc
    return row


@router.delete("/vault/{name}")
def delete_vault_secret(name: str, db: Session = Depends(get_db)) -> dict:
    if not delete_vault(db, name):
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Secret not found"))
    db.commit()
    return {"ok": True}
