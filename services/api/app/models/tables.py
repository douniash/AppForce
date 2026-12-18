import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="owner")


class StackProfile(Base):
    __tablename__ = "stack_profiles"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    targets: Mapped[list] = mapped_column(JSON, default=list)
    test_command: Mapped[str | None] = mapped_column(String(512))
    build_command: Mapped[str | None] = mapped_column(String(512))
    sandbox_image: Mapped[str | None] = mapped_column(String(256))
    contract_artifact_type: Mapped[str | None] = mapped_column(String(64))


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    autonomy: Mapped[str] = mapped_column(String(32), nullable=False, default="semi_autonomous")
    budget_eur: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    owner: Mapped["User"] = relationship(back_populates="projects")
    profiles: Mapped[list["ProjectProfile"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    requirement_versions: Mapped[list["RequirementVersion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectProfile(Base):
    __tablename__ = "project_profiles"
    __table_args__ = (UniqueConstraint("project_id", "profile_key", name="uq_project_profile"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    profile_key: Mapped[str] = mapped_column(ForeignKey("stack_profiles.key"), nullable=False)
    target: Mapped[str | None] = mapped_column(String(32))

    project: Mapped["Project"] = relationship(back_populates="profiles")


class AgentDefinition(Base):
    __tablename__ = "agent_definitions"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(128), nullable=False)
    model_class: Mapped[str] = mapped_column(String(32), nullable=False)
    allowed_profiles: Mapped[list] = mapped_column(JSON, default=list)
    allowed_tools: Mapped[list] = mapped_column(JSON, default=list)
    max_cost_eur_per_task: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    max_runtime_minutes: Mapped[int] = mapped_column(nullable=False)
    max_retries: Mapped[int] = mapped_column(default=3)
    write_paths_policy: Mapped[str] = mapped_column(String(64), default="declared_ownership")
    approval_rules: Mapped[list] = mapped_column(JSON, default=list)
    expected_artifacts: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="active")

    prompt_versions: Mapped[list["AgentPromptVersion"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )


class AgentPromptVersion(Base):
    __tablename__ = "agent_prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_key: Mapped[str] = mapped_column(ForeignKey("agent_definitions.key"), nullable=False)
    version: Mapped[int] = mapped_column(nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str] = mapped_column(String(64), default="system")

    agent: Mapped["AgentDefinition"] = relationship(back_populates="prompt_versions")


class SecretRef(Base):
    __tablename__ = "secret_refs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(64), default="platform")
    backend: Mapped[str] = mapped_column(String(32), default="keyring")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RequirementVersion(Base):
    __tablename__ = "requirement_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    number: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    plan_summary: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="requirement_versions")
    items: Mapped[list["RequirementItem"]] = relationship(
        back_populates="version", cascade="all, delete-orphan"
    )
    messages: Mapped[list["RequirementMessage"]] = relationship(
        back_populates="version", cascade="all, delete-orphan", order_by="RequirementMessage.created_at"
    )


class RequirementItem(Base):
    __tablename__ = "requirement_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    version_id: Mapped[str] = mapped_column(ForeignKey("requirement_versions.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info")
    sort_order: Mapped[int] = mapped_column(default=0)

    version: Mapped["RequirementVersion"] = relationship(back_populates="items")


class RequirementMessage(Base):
    __tablename__ = "requirement_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    version_id: Mapped[str] = mapped_column(ForeignKey("requirement_versions.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    version: Mapped["RequirementVersion"] = relationship(back_populates="messages")


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    requirement_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("requirement_versions.id")
    )
    task_id: Mapped[str | None] = mapped_column(String(36))
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    version_id: Mapped[str | None] = mapped_column(ForeignKey("requirement_versions.id"))
    task_id: Mapped[str | None] = mapped_column(String(36))
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    uri: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UsageRecord(Base):
    __tablename__ = "usage_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"))
    task_id: Mapped[str | None] = mapped_column(String(36))
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="anthropic")
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_key: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cache_read_tokens: Mapped[int] = mapped_column(default=0)
    cache_write_tokens: Mapped[int] = mapped_column(default=0)
    cost_eur: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False)
    usd_to_eur: Mapped[float] = mapped_column(Numeric(8, 6), default=0.92)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str | None] = mapped_column(String(36))
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    payload_redacted: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)