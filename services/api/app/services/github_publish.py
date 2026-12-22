"""Publish a finished factory workspace as a pull request into develop. Never pushes main."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project, RepositoryBinding, Task, UsageRecord, WorkflowRun
from app.services.sandbox import workspace_dir

_REPO_ROOT = Path(__file__).resolve().parents[4]
REPOS_ROOT = _REPO_ROOT / "data" / "repos"
_PROTECTED = frozenset({"main", "master"})
_SKIP_NAMES = {".git", ".pytest_cache", "__pycache__", "node_modules", ".next"}
_GH_CANDIDATES = (
    Path(r"C:\Program Files\GitHub CLI\gh.exe"),
    Path(r"C:\Program Files (x86)\GitHub CLI\gh.exe"),
)


class PublishError(RuntimeError):
    pass


def gh_executable() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for candidate in _GH_CANDIDATES:
        if candidate.is_file():
            return str(candidate)
    return None


def github_ready() -> tuple[bool, str]:
    exe = gh_executable()
    if not exe:
        return False, "GitHub CLI not installed"
    try:
        result = subprocess.run(
            [exe, "auth", "status"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "gh auth status timed out"
    if result.returncode != 0:
        return False, "Not logged in to GitHub. Run gh auth login."
    return True, "GitHub CLI authenticated"


def _run(argv: list[str], *, cwd: Path | None = None, timeout: int = 120) -> str:
    result = subprocess.run(
        argv,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise PublishError(detail[:1500])
    return (result.stdout or "").strip()


def _gh(args: list[str], *, timeout: int = 120) -> str:
    exe = gh_executable()
    if not exe:
        raise PublishError("GitHub CLI not installed")
    return _run([exe, *args], timeout=timeout)


def _git(repo: Path, args: list[str]) -> str:
    return _run(["git", *args], cwd=repo)


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:80] or "appforge-project"


def _owner() -> str:
    return _gh(["api", "user", "--jq", ".login"])


def _repo_exists(owner: str, repo: str) -> bool:
    exe = gh_executable()
    if not exe:
        raise PublishError("GitHub CLI not installed")
    result = subprocess.run(
        [exe, "repo", "view", f"{owner}/{repo}", "--json", "name"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return result.returncode == 0


def _ensure_remote(owner: str, project: Project) -> tuple[str, str]:
    base = _slug(project.name)
    repo = base
    suffix = 2
    while _repo_exists(owner, repo):
        repo = f"{base}-{suffix}"
        suffix += 1
    _gh(["repo", "create", f"{owner}/{repo}", "--private", "--disable-wiki"])
    ensure_develop_branch(project, owner, repo)
    return owner, repo


def _assert_not_protected(branch: str) -> None:
    if branch in _PROTECTED:
        raise PublishError(f"Refusing to push protected branch {branch}")


def push_branch(local: Path, branch: str) -> None:
    """Push one project branch to origin. Never pushes main or master."""
    name = (branch or "").strip()
    if not name or name.startswith("-") or ".." in name or name.startswith("refs/"):
        raise PublishError("Branch name is not valid")
    _assert_not_protected(name)
    remotes = _git(local, ["remote"])
    if "origin" not in remotes.split():
        raise PublishError("The project repository has no GitHub remote")
    _git(local, ["push", "-u", "origin", f"refs/heads/{name}:refs/heads/{name}"])


def _copy_workspace(project_id: str, dest: Path) -> None:
    source = workspace_dir(project_id)
    for path in source.rglob("*"):
        if any(part in _SKIP_NAMES for part in path.parts):
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def is_project_checkout(local: Path) -> bool:
    if not local.is_dir():
        return False
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=local,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return False
    return Path(result.stdout.strip()).resolve() == local.resolve()


def clear_invalid_checkout(local: Path) -> None:
    if not local.exists() or is_project_checkout(local):
        return
    leftovers = [path.name for path in local.iterdir()]
    if any(name != ".git" for name in leftovers):
        raise PublishError("The local checkout is not this project's repository")
    def _clear_readonly(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    shutil.rmtree(local, onexc=_clear_readonly)


def _ensure_local_repo(
    project: Project,
    owner: str,
    repo: str,
    remote_url: str | None = None,
) -> Path:
    local = REPOS_ROOT / project.id
    remote = remote_url or f"https://github.com/{owner}/{repo}.git"
    clear_invalid_checkout(local)
    if not is_project_checkout(local):
        local.mkdir(parents=True, exist_ok=True)
        _git(local, ["init", "-b", "develop"])
        _git(local, ["remote", "add", "origin", remote])
    else:
        remotes = _git(local, ["remote"])
        if "origin" not in remotes.split():
            _git(local, ["remote", "add", "origin", remote])
    return local


def ensure_develop_branch(
    project: Project,
    owner: str,
    repo: str,
    remote_url: str | None = None,
) -> Path:
    remote = remote_url or f"https://github.com/{owner}/{repo}.git"
    local = _ensure_local_repo(project, owner, repo, remote)
    if _remote_has_branch(local, "develop"):
        _git(local, ["fetch", "origin", "develop"])
        _git(local, ["checkout", "-B", "develop", "origin/develop"])
        return local

    _git(local, ["checkout", "-B", "develop"])
    readme = local / "README.md"
    if not readme.exists():
        readme.write_text(
            f"# {project.name}\n\nIntegration branch for AppForge. Application changes arrive by pull request.\n",
            encoding="utf-8",
        )
    has_head = True
    try:
        _git(local, ["rev-parse", "--verify", "HEAD"])
    except PublishError:
        has_head = False
    if _git(local, ["status", "--porcelain"]) or not has_head:
        _git(local, ["add", "README.md"])
        _git(
            local,
            [
                "-c",
                "user.name=AppForge",
                "-c",
                "user.email=noreply@users.noreply.github.com",
                "commit",
                "-m",
                "Start the develop branch",
            ],
        )
    _assert_not_protected("develop")
    _git(local, ["push", "-u", "origin", "develop"])
    if "github.com" in remote:
        _gh(["repo", "edit", f"{owner}/{repo}", "--default-branch", "develop"])
    return local


def _remote_has_branch(local: Path, branch: str) -> bool:
    _assert_not_protected(branch)
    result = subprocess.run(
        ["git", "ls-remote", "--heads", "origin", branch],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise PublishError((result.stderr or "git ls-remote failed").strip()[:800])
    return bool(result.stdout.strip())


def _pr_body(db: Session, run: WorkflowRun, project: Project) -> str:
    tasks = list(db.scalars(select(Task).where(Task.run_id == run.id).order_by(Task.sort_order)).all())
    task_ids = [task.id for task in tasks]
    reports = []
    if task_ids:
        reports = list(
            db.scalars(
                select(Artifact)
                .where(Artifact.task_id.in_(task_ids), Artifact.type == "test_report")
                .order_by(Artifact.created_at)
            ).all()
        )
    cost = 0.0
    if task_ids:
        rows = db.scalars(select(UsageRecord).where(UsageRecord.task_id.in_(task_ids))).all()
        cost = sum(float(row.cost_eur) for row in rows)
    lines = [
        f"Factory run `{run.id}` for {project.name}.",
        "",
        "## Tasks",
    ]
    for task in tasks:
        lines.append(f"- {task.key} ({task.agent_key}): {task.status}")
    lines.extend(["", "## Test reports"])
    if reports:
        for report in reports:
            lines.append(f"- {report.title}")
    else:
        lines.append("- No sandbox reports stored.")
    lines.extend(["", f"## Cost", f"EUR {cost:.4f}", "", "Base branch: `develop`. This pull request does not target `main`."])
    return "\n".join(lines)


def publish_run_pull_request(db: Session, run: WorkflowRun) -> RepositoryBinding:
    ok, message = github_ready()
    if not ok:
        raise PublishError(message)
    project = db.get(Project, run.project_id)
    if not project:
        raise PublishError("Project not found")

    binding = db.get(RepositoryBinding, project.id)
    owner = binding.github_owner if binding else _owner()
    if binding:
        repo = binding.github_repo
    else:
        owner, repo = _ensure_remote(owner, project)
        binding = RepositoryBinding(
            project_id=project.id,
            github_owner=owner,
            github_repo=repo,
            default_branch="develop",
            develop_branch="develop",
            remote_url=f"https://github.com/{owner}/{repo}",
        )
        db.add(binding)
        db.commit()

    local = ensure_develop_branch(project, owner, repo, binding.remote_url)
    _git(local, ["fetch", "origin", "develop"])
    _git(local, ["checkout", "-B", "develop", "origin/develop"])

    from app.services.worktree import integration_branch

    branch = integration_branch(run)
    present = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if present.returncode != 0:
        branch = f"run/{run.id[:8]}"
        _assert_not_protected(branch)
        _git(local, ["checkout", "-B", branch, "develop"])
        _copy_workspace(project.id, local)
    else:
        _git(local, ["checkout", branch])
    from app.services.ci import record_ci_status, workflow_for_project

    workflow = local / ".github" / "workflows" / "appforge.yml"
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text(workflow_for_project(db, project), encoding="utf-8")
    _git(local, ["add", "-A"])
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
                f"Add factory implementation\n\nRun: {run.id}",
            ],
        )
    _assert_not_protected(branch)
    try:
        _git(local, ["push", "-u", "origin", branch])
    except PublishError as exc:
        detail = str(exc)
        if "workflow" not in detail.lower():
            raise
        workflow.unlink(missing_ok=True)
        _git(local, ["add", "-A"])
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
                    f"Remove CI workflow the token cannot push\n\nRun: {run.id}",
                ],
            )
        _git(local, ["push", "-u", "origin", branch])
        record_ci_status(
            db,
            project.id,
            status="unavailable",
            detail="GitHub token cannot push workflow files. The pull request was opened without CI.",
            run=run,
        )

    existing = _gh(
        [
            "pr",
            "list",
            "--repo",
            f"{owner}/{repo}",
            "--head",
            branch,
            "--base",
            "develop",
            "--json",
            "url",
            "--jq",
            ".[0].url // empty",
        ]
    )
    if existing:
        url = existing
    else:
        url = _gh(
            [
                "pr",
                "create",
                "--repo",
                f"{owner}/{repo}",
                "--base",
                "develop",
                "--head",
                branch,
                "--title",
                f"{project.name}: factory run {run.id[:8]}",
                "--body",
                _pr_body(db, run, project),
            ]
        )

    binding.pull_request_url = url.splitlines()[-1].strip()
    binding.pull_request_branch = branch
    db.add(
        Artifact(
            project_id=project.id,
            version_id=run.requirement_version_id,
            type="pull_request",
            title=f"Pull request into develop",
            body=binding.pull_request_url,
            uri=binding.pull_request_url,
        )
    )
    return binding
