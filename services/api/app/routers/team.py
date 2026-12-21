from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import TeamMember
from app.schemas.common import error_dict
from app.schemas.team import TeamMemberCreate, TeamMemberOut, TeamMemberPatch, TeamOut
from app.services.auth import AuthError
from app.services.teams import add_member, ensure_default_team, list_members, remove_member, role_for, update_member_role

router = APIRouter(prefix="/team", tags=["team"])


def _member_out(row: TeamMember) -> TeamMemberOut:
    return TeamMemberOut(
        id=row.id,
        user_id=row.user_id,
        email=row.user.email,
        display_name=row.user.display_name,
        role=row.role,
    )


def _team_out(db: Session, request: Request) -> TeamOut:
    team = ensure_default_team(db)
    role = role_for(db, request.state.user) or "viewer"
    members = [_member_out(row) for row in list_members(db)]
    return TeamOut(id=team.id, name=team.name, role=role, members=members)


@router.get("", response_model=TeamOut)
def get_team(request: Request, db: Session = Depends(get_db)) -> TeamOut:
    payload = _team_out(db, request)
    db.commit()
    return payload


@router.post("/members", response_model=TeamOut, status_code=201)
def create_member(body: TeamMemberCreate, request: Request, db: Session = Depends(get_db)) -> TeamOut:
    try:
        add_member(db, request.state.user, body.email, body.display_name, body.password, body.role)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 403 if exc.code == "forbidden" else 409 if exc.code == "email_taken" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return _team_out(db, request)


@router.patch("/members/{member_id}", response_model=TeamOut)
def patch_member(member_id: str, body: TeamMemberPatch, request: Request, db: Session = Depends(get_db)) -> TeamOut:
    try:
        update_member_role(db, request.state.user, member_id, body.role)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 403 if exc.code in {"forbidden", "owner_locked"} else 404 if exc.code == "not_found" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return _team_out(db, request)


@router.delete("/members/{member_id}", response_model=TeamOut)
def delete_member(member_id: str, request: Request, db: Session = Depends(get_db)) -> TeamOut:
    try:
        remove_member(db, request.state.user, member_id)
        db.commit()
    except AuthError as exc:
        db.rollback()
        status = 403 if exc.code in {"forbidden", "owner_locked"} else 404 if exc.code == "not_found" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return _team_out(db, request)
