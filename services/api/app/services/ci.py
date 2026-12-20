"""GitHub Actions that run the same commands as the sandbox."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project, ProjectProfile, Task, WorkflowRun
from app.services.cost import notify_once
from app.services.profile_catalog import load_profile

_WEB = """  web:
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
      - run: node -e "const scripts=(require('./package.json').scripts)||{}; if (scripts.build) require('child_process').execSync('npm run build',{stdio:'inherit'})"
"""

_API = """  api:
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
        "\"on\":\n"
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


_CI_BRANCH = "ci/workflow"


def refresh_project_ci(db: Session, project: Project) -> dict:
    """Open a develop PR with the sandbox workflow when needed, then store the latest Actions result."""
    from app.models.tables import RepositoryBinding
    from app.services.github_publish import (
        PublishError,
        _gh,
        _git,
        ensure_develop_branch,
        github_ready,
    )

    ready, message = github_ready()
    if not ready:
        record_ci_status(db, project.id, status="unavailable", detail=message)
        db.commit()
        return latest_ci(db, project.id) or {"status": "unavailable", "detail": message}

    binding = db.get(RepositoryBinding, project.id)
    if binding is None:
        detail = "This project has no GitHub repository yet."
        record_ci_status(db, project.id, status="unavailable", detail=detail)
        db.commit()
        return latest_ci(db, project.id) or {"status": "unavailable", "detail": detail}

    owner = binding.github_owner
    repo = binding.github_repo
    try:
        local = ensure_develop_branch(project, owner, repo, binding.remote_url)
        _git(local, ["fetch", "origin", "develop"])
        workflow_on_develop = _workflow_on_develop(local)
        if not workflow_on_develop:
            _open_workflow_pull_request(db, local, project, owner, repo)
        status, detail = _latest_actions_result(owner, repo, waiting=not workflow_on_develop)
    except PublishError as exc:
        status, detail = "unavailable", str(exc)[:1500]
    record_ci_status(db, project.id, status=status, detail=detail)
    db.commit()
    return latest_ci(db, project.id) or {"status": status, "detail": detail}


def _workflow_on_develop(local) -> bool:
    from app.services.github_publish import PublishError, _git

    try:
        _git(local, ["cat-file", "-e", "origin/develop:.github/workflows/appforge.yml"])
        return True
    except PublishError:
        return False


def _open_workflow_pull_request(db: Session, local, project: Project, owner: str, repo: str) -> str:
    from app.services.github_publish import PublishError, _assert_not_protected, _gh, _git

    _assert_not_protected(_CI_BRANCH)

    try:
        _git(local, ["fetch", "origin", _CI_BRANCH])
        _git(local, ["checkout", "-B", _CI_BRANCH, f"origin/{_CI_BRANCH}"])
    except PublishError:
        _git(local, ["checkout", "-B", _CI_BRANCH, "origin/develop"])
    workflow = local / ".github" / "workflows" / "appforge.yml"
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text(workflow_for_project(db, project), encoding="utf-8")
    _git(local, ["add", ".github/workflows/appforge.yml"])
    if _git(local, ["status", "--porcelain"]):
        _git(
            local,
            [
                "-c",
                "user.name=AppForge factory",
                "-c",
                "user.email=noreply@users.noreply.github.com",
                "commit",
                "-m",
                "Add AppForge CI workflow",
            ],
        )
    _git(local, ["push", "-u", "origin", _CI_BRANCH])
    existing = _gh(
        [
            "pr",
            "list",
            "--repo",
            f"{owner}/{repo}",
            "--head",
            _CI_BRANCH,
            "--base",
            "develop",
            "--json",
            "url",
            "--jq",
            ".[0].url // empty",
        ]
    )
    if existing:
        return existing
    return _gh(
        [
            "pr",
            "create",
            "--repo",
            f"{owner}/{repo}",
            "--base",
            "develop",
            "--head",
            _CI_BRANCH,
            "--title",
            f"{project.name}: add CI workflow",
            "--body",
            "Adds the AppForge GitHub Actions workflow. It runs the same test commands as the sandbox.",
        ]
    )


def _latest_actions_result(owner: str, repo: str, *, waiting: bool) -> tuple[str, str]:
    from app.services.github_publish import _gh

    raw = _gh(
        [
            "run",
            "list",
            "--repo",
            f"{owner}/{repo}",
            "--limit",
            "10",
            "--json",
            "conclusion,status,displayTitle,url,workflowName,headBranch",
        ]
    )
    try:
        runs = json.loads(raw or "[]")
    except json.JSONDecodeError:
        runs = []
    matches = [
        row
        for row in runs
        if isinstance(row, dict)
        and (
            row.get("workflowName") in {"AppForge", ".github/workflows/appforge.yml"}
            or row.get("headBranch") == _CI_BRANCH
        )
    ]
    match = next((row for row in matches if row.get("status") != "completed"), None) or (
        matches[0] if matches else None
    )
    if match is None:
        detail = (
            "CI workflow pull request is open. Waiting for GitHub Actions."
            if waiting
            else "No GitHub Actions run stored yet."
        )
        return "pending", detail
    state = str(match.get("status") or "")
    conclusion = str(match.get("conclusion") or "")
    url = str(match.get("url") or "")
    title = str(match.get("displayTitle") or "AppForge")
    if state != "completed":
        return "pending", f"{title} is {state or 'queued'}. {url}".strip()
    if conclusion == "success":
        return "success", f"{title} passed. {url}".strip()
    return "failure", f"{title} {conclusion or 'failed'}. {url}".strip()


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
