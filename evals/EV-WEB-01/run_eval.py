"""Run EV-WEB-01: sandbox profile gates (AC-05) and develop-only publish rules (AC-08)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_ROOT = ROOT / "services" / "api"
sys.path.insert(0, str(API_ROOT))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models.tables import EvalRun  # noqa: E402
from app.services.github_publish import PublishError, _assert_not_protected, gh_executable  # noqa: E402
from app.services.sandbox import prepare_workspace, run_commands  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixture"
GYM_REPO = "douniash/gym-online-booking"


def _copy_fixture(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(FIXTURE, dest)


def _run_profile(root: Path, task_key: str) -> tuple[int, str]:
    image, workdir, commands = prepare_workspace("ev-web-01", task_key, root)
    result = run_commands(
        project_id="ev-web-01",
        image=image,
        workdir=workdir,
        commands=commands,
        host_root=root,
        timeout_seconds=900,
    )
    detail = (result.stdout or "") + "\n" + (result.stderr or "")
    return result.exit_code, detail[-2000:]


def check_ac05() -> list[str]:
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ev-web-01-") as tmp:
        root = Path(tmp) / "pass"
        _copy_fixture(root)
        api_code, api_detail = _run_profile(root, "api_impl")
        if api_code != 0:
            failures.append(f"API pytest failed: {api_detail}")
        web_code, web_detail = _run_profile(root, "web_impl")
        if web_code != 0:
            failures.append(f"Web test/build failed: {web_detail}")

        broken = Path(tmp) / "fail"
        _copy_fixture(broken)
        test_file = broken / "apps" / "api" / "tests" / "test_booking.py"
        test_file.write_text("def test_intentional_failure():\n    assert False\n", encoding="utf-8")
        fail_code, _ = _run_profile(broken, "api_impl")
        if fail_code == 0:
            failures.append("Intentional API failure returned exit code 0")
    return failures


def check_ac08() -> list[str]:
    failures: list[str] = []
    try:
        _assert_not_protected("main")
        failures.append("Publish allowed branch main")
    except PublishError:
        pass
    try:
        _assert_not_protected("master")
        failures.append("Publish allowed branch master")
    except PublishError:
        pass

    gh = gh_executable()
    if not gh:
        failures.append("GitHub CLI is not available for the AC-08 check")
        return failures
    pr = subprocess.run(
        [gh, "pr", "view", "1", "--repo", GYM_REPO, "--json", "baseRefName,state,url"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if pr.returncode != 0:
        failures.append((pr.stderr or pr.stdout or "gh pr view failed").strip()[:400])
        return failures
    payload = json.loads(pr.stdout)
    if payload.get("baseRefName") != "develop":
        failures.append(f"PR base is {payload.get('baseRefName')}, not develop")
    branches = subprocess.run(
        [gh, "api", f"repos/{GYM_REPO}/branches", "--jq", ".[].name"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    names = {line.strip() for line in (branches.stdout or "").splitlines() if line.strip()}
    if "main" in names or "master" in names:
        failures.append("Protected branch exists on the generated repository")
    if "develop" not in names:
        failures.append("develop branch is missing on the generated repository")
    return failures


def main() -> int:
    Base.metadata.create_all(bind=engine)
    started = datetime.now(timezone.utc)
    failures = check_ac05() + check_ac08()
    status = "passed" if not failures else "failed"
    detail = "EV-WEB-01 passed" if not failures else "\n".join(failures)
    db = SessionLocal()
    try:
        db.add(
            EvalRun(
                case_key="EV-WEB-01",
                status=status,
                detail=detail[:4000],
                started_at=started,
                finished_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()
    print(detail)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
