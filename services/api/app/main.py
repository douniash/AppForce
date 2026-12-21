from contextlib import asynccontextmanager

from sqlalchemy import text

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import SessionLocal, engine
from app.routers import (
    agents,
    api_tokens,
    approvals,
    auth,
    events,
    inbox,
    maintenance,
    memory,
    models_router,
    notifications,
    platform_p8,
    projects,
    public_api,
    requirements,
    runs,
    tasks,
    team,
)
from app.schemas.common import error_dict
from app.services.api_tokens import user_for_api_token
from app.services.auth import COOKIE_NAME, user_for_token
from app.services.schema import upgrade_schema
from app.services.seed import ensure_seed_data
from app.services.teams import ADMIN_ROLES, WRITE_ROLES, role_for

_PUBLIC_PATHS = {
    "/health",
    "/auth/status",
    "/auth/setup",
    "/auth/login",
    "/auth/logout",
    "/auth/2fa/verify",
    "/docs",
    "/openapi.json",
    "/redoc",
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - startup guard
        raise RuntimeError(
            "Cannot connect to PostgreSQL. Create the appforge database — "
            "see docs/setup/postgresql.md — and check DATABASE_URL in .env"
        ) from exc
    upgrade_schema()
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()
    yield


app = FastAPI(title="AppForge AI Control Plane", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def require_session(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path in _PUBLIC_PATHS or path.startswith("/docs"):
        return await call_next(request)
    db = SessionLocal()
    db.expire_on_commit = False
    try:
        user = _user_from_request(db, request)
        if user is not None:
            db.expunge(user)
        db.commit()
    finally:
        db.close()
    if user is None:
        return JSONResponse(status_code=401, content=error_dict("unauthenticated", "Sign in required"))
    request.state.user = user
    denied = _permission_denied(request, user)
    if denied:
        return denied
    return await call_next(request)


def _user_from_request(db, request: Request):
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return user_for_api_token(db, header.split(" ", 1)[1].strip())
    return user_for_token(db, request.cookies.get(COOKIE_NAME))


def _permission_denied(request: Request, user) -> JSONResponse | None:
    if request.method in {"GET", "HEAD"} or request.url.path.startswith("/auth/"):
        return None
    db = SessionLocal()
    try:
        role = role_for(db, user)
    finally:
        db.close()
    if role is None:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "No team membership"))
    path = request.url.path
    if path.startswith("/api-tokens"):
        return None
    if path.startswith("/team") and role not in ADMIN_ROLES:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner or an admin can manage the team"))
    if path.startswith("/secrets") and role != "owner":
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner can change platform secrets"))
    if path.startswith("/vault") and role != "owner":
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner can change the vault"))
    if path.startswith(("/notification-channels", "/billing", "/marketplace", "/workflows")) and role not in ADMIN_ROLES:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner or an admin can change this platform setting"))
    if request.method == "DELETE" and path.startswith("/projects/") and path.count("/") == 2 and role not in ADMIN_ROLES:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner or an admin can delete a project"))
    if path.startswith("/agents/") and request.method == "PATCH" and role not in ADMIN_ROLES:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Only the owner or an admin can change agents"))
    if role not in WRITE_ROLES:
        return JSONResponse(status_code=403, content=error_dict("forbidden", "Viewers can read, not change, this workspace"))
    return None


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(api_tokens.router)
app.include_router(public_api.router)
app.include_router(team.router)
app.include_router(projects.router)
app.include_router(maintenance.router)
app.include_router(memory.router)
app.include_router(agents.router)
app.include_router(models_router.router)
app.include_router(requirements.router)
app.include_router(approvals.router)
app.include_router(inbox.router)
app.include_router(runs.router)
app.include_router(events.router)
app.include_router(tasks.router)
app.include_router(notifications.router)
app.include_router(platform_p8.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_dict("http_error", str(exc.detail)),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=error_dict("validation_error", str(exc.errors()[0].get("msg", "Invalid request"))),
    )