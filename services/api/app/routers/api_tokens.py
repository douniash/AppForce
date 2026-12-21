from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.api_tokens import ApiTokenCreate, ApiTokenCreatedOut, ApiTokenOut
from app.schemas.common import error_dict
from app.services.api_tokens import issue_token, list_tokens, revoke_token

router = APIRouter(prefix="/api-tokens", tags=["api-tokens"])


def _out(row) -> ApiTokenOut:
    return ApiTokenOut(
        id=row.id,
        name=row.name,
        token_prefix=row.token_prefix,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
    )


@router.get("", response_model=list[ApiTokenOut])
def get_tokens(request: Request, db: Session = Depends(get_db)) -> list[ApiTokenOut]:
    return [_out(row) for row in list_tokens(db, request.state.user)]


@router.post("", response_model=ApiTokenCreatedOut, status_code=201)
def create_token(body: ApiTokenCreate, request: Request, db: Session = Depends(get_db)) -> ApiTokenCreatedOut:
    row, secret = issue_token(db, request.state.user, body.name)
    db.commit()
    return ApiTokenCreatedOut(token=secret, **_out(row).model_dump())


@router.delete("/{token_id}", response_model=dict)
def delete_token(token_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    if not revoke_token(db, request.state.user, token_id):
        raise HTTPException(status_code=404, detail=error_dict("not_found", "API token not found"))
    db.commit()
    return {"ok": True}
