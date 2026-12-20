"""GitHub Actions that run the same commands as the sandbox."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project, ProjectProfile, Task, WorkflowRun
from app.services.cost import notify_once
from app.services.profile_catalog import load_profile

_WEB = """  web:
    if: hashFiles('apps/web/package.json') != ''
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: apps/web
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "22"
      - run: npm test
      - run: npm run build
"""

_API = """  api:
    if: hashFiles('apps/api/requirements.txt') != ''
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: apps/api
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: pytest
"""

_MOBILE = """  mobile:
    if: hashFiles('apps/mobile/pubspec.yaml') != ''
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: apps/mobile
    steps:
      - uses: actions/checkout@v4
      - uses: subosito/flutter-action@v2
        with:
          flutter-version: "3.50.3"
      - run: flutter pub get
      - run: flutter test
      - run: flutter build apk --debug
"""


def workflow_for_profiles(profile_keys: set[str]) -> str:
    jobs: list[str] = []
    if "web-next" in profile_keys:
        jobs.append(_WEB)
    if "rest-fastapi" in profile_keys:
        jobs.append(_API)
    if "mobile-flutter" in profile_keys or "mobile-maui" in profile_keys:
        if "mobile-flutter" in profile_keys:
            jobs.append(_MOBILE)
    if not jobs:
        jobs.append(_WEB)
    return (
        "name: AppForge\n"
        "on:\n"
        "  pull_request:\n"
        "    branches: [develop]\n"
        "jobs:\n" + "".join(jobs)
    )


def workflow_for_project(db: Session, project: Project) -> str:
    keys = {row.profile_key for row in db.query(ProjectProfile).filter(ProjectProfile.project_id == project.id)}
    if not keys and project.profiles:
        keys = {row.profile_key for row in project.profiles}
    return workflow_for_profiles(keys)


def profile_commands(profile_key: str) -> list[list[str]]:
    profile = load_profile(profile_key)
    commands = profile.get("commands") or {}
    if profile_key == "web-next":
        return [list(commands["test"]), list(commands["build_if_script"])]
    if profile_key == "mobile-flutter":
        return [list(commands["deps"]), list(commands["test"]), list(commands["build"])]
    if profile_key == "rest-fastapi":
        api = (profile.get("tasks") or {}).get("api") or {}
        return [list(item) for item in api.get("commands") or []]
    return [list(item) for item in commands.values()] if isinstance(commands, dict) else []


def record_ci_status(
    db: Session,
    project_id: str,
    *,
    status: str,
    detail: str,
    run: WorkflowRun | None = None,
) -> Artifact:
    artifact = Artifact(
        project_id=project_id,
        version_id=run.requirement_version_id if run else None,
        type="ci_status",
        title=f"CI {status}",
        body=json.dumps({"status": status, "detail": detail[:2000]}),
    )
    db.add(artifact)
    db.flush()
    if status == "failure":
        notify_once(
            db,
            project_id=project_id,
            type=f"ci.failed.{project_id[:8]}",
            title="GitHub Actions failed",
            body=detail[:500] or "CI failed. A defect was opened when a factory run was active.",
        )
        if run:
            _open_ci_defect(db, run, detail)
    return artifact


def latest_ci(db: Session, project_id: str) -> dict | None:
    row = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "ci_status")
        .order_by(Artifact.created_at.desc())
    )
    if not row or not row.body:
        return None
    try:
        data = json.loads(row.body)
    except json.JSONDecodeError:
        return {"status": "unknown", "detail": row.body}
    return data if isinstance(data, dict) else None


def _open_ci_defect(db: Session, run: WorkflowRun, detail: str) -> Task | None:
    from app.orchestration.failures import _open_defect

    owner = next(
        (item for item in run.tasks if item.key in ("web_impl", "api_impl", "mobile_impl")),
        None,
    )
    if not owner:
        return None
    return _open_defect(db, run, owner, f"CI failed: {detail}"[:2000])
