from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models.tables import AuditEvent, SecretRef
from app.schemas.common import error_dict
from app.schemas.models import ModelClassOut, ModelsOut, PingOut, PlatformStatusOut, SecretPut
from app.services import gateway
from app.services.platform import docker_reachable, github_cli_configured
from app.services.benchmark import run_benchmark
from app.services.secrets import has_secret, set_secret

router = APIRouter(tags=["models"])


@router.get("/models", response_model=ModelsOut)
def get_models() -> ModelsOut:
    return ModelsOut(
        primary_provider="anthropic",
        fallback_provider="openai",
        classes=[
            ModelClassOut(
                name="planner",
                primary_model=settings.planner_model,
                fallback_model=settings.fallback_planner_model,
            ),
            ModelClassOut(
                name="coder",
                primary_model=settings.coder_model,
                fallback_model=settings.fallback_coder_model,
            ),
            ModelClassOut(
                name="cheap",
                primary_model=settings.cheap_model,
                fallback_model=settings.fallback_cheap_model,
            ),
        ],
        anthropic_api_key_set=has_secret("anthropic_api_key"),
        openai_api_key_set=has_secret("openai_api_key"),
    )


@router.post("/evals/benchmark")
def benchmark_models(body: dict | None = None, db: Session = Depends(get_db)) -> dict:
    models = None
    if isinstance(body, dict):
        raw = body.get("models")
        if isinstance(raw, list):
            models = [str(item) for item in raw]
    try:
        return run_benchmark(db, models)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_dict("invalid_models", str(exc))) from exc
    except gateway.GatewayError as exc:
        raise HTTPException(
            status_code=exc.status_code or 503,
            detail=error_dict(exc.code, exc.message),
        ) from exc


@router.post("/models/ping", response_model=PingOut)
async def ping_models() -> PingOut:
    try:
        result = await gateway.ping_anthropic_cheap()
    except gateway.GatewayError as exc:
        raise HTTPException(
            status_code=exc.status_code or 503,
            detail=error_dict(exc.code, exc.message),
        ) from exc
    return PingOut(**result)


@router.put("/secrets/{name}")
def put_secret(name: str, body: SecretPut, db: Session = Depends(get_db)) -> dict:
    allowed = {"anthropic_api_key", "openai_api_key", "github_token"}
    if name not in allowed:
        raise HTTPException(status_code=422, detail=error_dict("invalid_name", "Secret not allowed"))

    set_secret(name, body.value)
    ref = db.scalar(select(SecretRef).where(SecretRef.name == name))
    if ref is None:
        db.add(SecretRef(name=name, scope="platform", backend="keyring"))
    db.add(
        AuditEvent(
            actor_type="user",
            actor_id="owner",
            action="secret.updated",
            entity_type="secret",
            entity_id=name,
            payload_redacted={"name": name},
        )
    )
    db.commit()
    return {"ok": True, "name": name}


@router.get("/platform/status", response_model=PlatformStatusOut)
def platform_status() -> PlatformStatusOut:
    docker_ok, docker_message = docker_reachable()
    github_ok, github_message = github_cli_configured()
    db_kind = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    return PlatformStatusOut(
        database=db_kind,
        docker_ok=docker_ok,
        docker_message=docker_message,
        github_ok=github_ok,
        github_message=github_message,
        owner_email=settings.owner_email,
    )