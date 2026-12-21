from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.routers.projects import create_project, get_project, list_projects
from app.schemas.api_tokens import PublicMeOut
from app.schemas.projects import ProjectCreate, ProjectOut
from app.services.teams import role_for

router = APIRouter(prefix="/v1", tags=["public-api"])


@router.get("/me", response_model=PublicMeOut)
def public_me(request: Request, db: Session = Depends(get_db)) -> PublicMeOut:
    user = request.state.user
    return PublicMeOut(email=user.email, display_name=user.display_name, role=role_for(db, user))


@router.get("/projects", response_model=list[ProjectOut])
def public_projects(db: Session = Depends(get_db)) -> list[ProjectOut]:
    return list_projects(db)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def public_project(project_id: str, db: Session = Depends(get_db)) -> ProjectOut:
    return get_project(project_id, db)


@router.post("/projects", response_model=ProjectOut, status_code=201)
def public_create_project(body: ProjectCreate, request: Request, db: Session = Depends(get_db)) -> ProjectOut:
    return create_project(body, request, db)
