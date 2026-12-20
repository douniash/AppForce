from contextlib import asynccontextmanager

from sqlalchemy import text

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import SessionLocal, engine
from app.routers import (
    agents,
    approvals,
    events,
    inbox,
    memory,
    models_router,
    notifications,
    projects,
    requirements,
    runs,
    tasks,
)
from app.schemas.common import error_dict
from app.services.schema import upgrade_schema
from app.services.seed import ensure_seed_data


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

app.include_router(projects.router)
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