"""remaining P8 platform tables

Revision ID: 0008_p8_platform
Revises: 0007_p8_api_tokens
Create Date: 2026-12-21 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0008_p8_platform"
down_revision: Union[str, Sequence[str], None] = "0007_p8_api_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "notification_channels" not in tables:
        op.create_table(
            "notification_channels",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("kind", sa.String(length=16), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("target_url", sa.String(length=512), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_status", sa.String(length=32), nullable=True),
            sa.Column("last_error", sa.String(length=300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    if "billing_invoices" not in tables:
        op.create_table(
            "billing_invoices",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("period", sa.String(length=7), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("amount_eur", sa.Numeric(12, 4), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("period"),
        )
    if "billing_invoice_lines" not in tables:
        op.create_table(
            "billing_invoice_lines",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("invoice_id", sa.String(length=36), nullable=False),
            sa.Column("description", sa.String(length=200), nullable=False),
            sa.Column("amount_eur", sa.Numeric(12, 4), nullable=False),
            sa.ForeignKeyConstraint(["invoice_id"], ["billing_invoices.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "marketplace_installs" not in tables:
        op.create_table(
            "marketplace_installs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("catalog_key", sa.String(length=64), nullable=False),
            sa.Column("installed_by", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("catalog_key"),
        )


def downgrade() -> None:
    op.drop_table("marketplace_installs")
    op.drop_table("billing_invoice_lines")
    op.drop_table("billing_invoices")
    op.drop_table("notification_channels")
