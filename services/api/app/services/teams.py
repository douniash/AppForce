"""Local workspace team. One default team holds every signed-in member."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models.tables import (
    ApiToken,
    AuthChallenge,
    AuthRecoveryCode,
    AuthSession,
    Notification,
    NotificationInvestigation,
    NotificationMessage,
    Project,
    Team,
    TeamMember,
    User,
)
from app.services.auth import AuthError, hash_password, validate_password

TEAM_NAME = "AppForge"
ROLES = ("owner", "admin", "member", "viewer")
ADMIN_ROLES = {"owner", "admin"}
WRITE_ROLES = {"owner", "admin", "member"}


def ensure_default_team(db: Session) -> Team:
    owner = db.scalar(select(User).where(User.email == settings.owner_email))
    if owner is None:
        raise AuthError("not_ready", "Owner user is not seeded")
    team = db.scalar(select(Team).order_by(Team.created_at.asc()).limit(1))
    if team is None:
        team = Team(name=TEAM_NAME)
        db.add(team)
        db.flush()
    membership = db.scalar(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == owner.id)
    )
    if membership is None:
        db.add(TeamMember(team_id=team.id, user_id=owner.id, role="owner"))
        db.flush()
    elif membership.role != "owner":
        membership.role = "owner"
    for project in db.scalars(select(Project).where(Project.team_id.is_(None))):
        project.team_id = team.id
    db.flush()
    return team


def membership_for(db: Session, user: User) -> TeamMember | None:
    return db.scalar(
        select(TeamMember)
        .options(selectinload(TeamMember.team), selectinload(TeamMember.user))
        .where(TeamMember.user_id == user.id)
    )


def role_for(db: Session, user: User) -> str | None:
    membership = membership_for(db, user)
    return membership.role if membership else None


def list_members(db: Session) -> list[TeamMember]:
    team = ensure_default_team(db)
    return list(
        db.scalars(
            select(TeamMember)
            .options(selectinload(TeamMember.user))
            .where(TeamMember.team_id == team.id)
            .order_by(TeamMember.created_at.asc())
        )
    )


def add_member(db: Session, actor: User, email: str, display_name: str, password: str, role: str) -> TeamMember:
    _require_admin(db, actor)
    if role not in {"admin", "member", "viewer"}:
        raise AuthError("invalid_role", "Role must be admin, member, or viewer")
    validate_password(password)
    normalized = email.strip().lower()
    if db.scalar(select(User).where(User.email == normalized)):
        raise AuthError("email_taken", "That email already has an account")
    team = ensure_default_team(db)
    user = User(email=normalized, display_name=display_name.strip(), password_hash=hash_password(password))
    db.add(user)
    db.flush()
    membership = TeamMember(team_id=team.id, user_id=user.id, role=role)
    db.add(membership)
    db.flush()
    return membership


def update_member_role(db: Session, actor: User, member_id: str, role: str) -> TeamMember:
    _require_admin(db, actor)
    if role not in {"admin", "member", "viewer"}:
        raise AuthError("invalid_role", "Role must be admin, member, or viewer")
    membership = db.get(TeamMember, member_id)
    if membership is None:
        raise AuthError("not_found", "Member not found")
    if membership.role == "owner":
        raise AuthError("owner_locked", "The team owner role cannot be changed")
    membership.role = role
    db.flush()
    return membership


def remove_member(db: Session, actor: User, member_id: str) -> None:
    _require_admin(db, actor)
    membership = db.get(TeamMember, member_id)
    if membership is None:
        raise AuthError("not_found", "Member not found")
    if membership.role == "owner":
        raise AuthError("owner_locked", "The team owner cannot be removed")
    user = db.get(User, membership.user_id)
    owner = db.scalar(select(User).where(User.email == settings.owner_email))
    if user is not None and owner is not None:
        for project in db.scalars(select(Project).where(Project.owner_id == user.id)):
            project.owner_id = owner.id
        notification_ids = list(db.scalars(select(Notification.id).where(Notification.user_id == user.id)).all())
        if notification_ids:
            db.execute(delete(NotificationMessage).where(NotificationMessage.notification_id.in_(notification_ids)))
            db.execute(
                delete(NotificationInvestigation).where(NotificationInvestigation.notification_id.in_(notification_ids))
            )
        db.execute(delete(Notification).where(Notification.user_id == user.id))
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        db.execute(delete(AuthChallenge).where(AuthChallenge.user_id == user.id))
        db.execute(delete(AuthRecoveryCode).where(AuthRecoveryCode.user_id == user.id))
        db.execute(delete(ApiToken).where(ApiToken.user_id == user.id))
    db.delete(membership)
    if user is not None:
        db.delete(user)
    db.flush()


def _require_admin(db: Session, actor: User) -> None:
    role = role_for(db, actor)
    if role not in ADMIN_ROLES:
        raise AuthError("forbidden", "Only the owner or an admin can manage the team")
