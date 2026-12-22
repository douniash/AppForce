"""Per-task git worktrees and the integrator that joins them before review."""

from __future__ import annotations

import fnmatch
import shutil
import subprocess
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.tables import Project, RepositoryBinding, Task, WorkflowRun
from app.services.github_publish import (
    PublishError,
    _ensure_local_repo,
    _ensure_remote,
    _owner,
    clear_invalid_checkout,
    ensure_develop_branch,
    github_ready,
    is_project_checkout,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
WORKTREES_ROOT = _REPO_ROOT / "data" / "worktrees"
REPOS_ROOT = _REPO_ROOT / "data" / "repos"

_BASE_TASK = {
    "database": "api_contract",
    "web_impl": "api_contract",
    "api_impl": "database",
    "qa_api": "api_impl",
    "qa_web": "web_impl",
    "screen_contract": "api_contract",
    "mobile_impl": "screen_contract",
    "qa_mobile": "mobile_impl",
    "change_impl": "repo_intel",
    "qa_change": "change_impl",
}

_GIT_ID = [
    "-c",
    "user.name=AppForge integrator",
    "-c",
    "user.email=noreply@users.noreply.github.com",
]

_ARCHITECT_GLOBS = ["contracts/**", "docs/**"]


class WorktreeError(RuntimeError):
    pass


class IntegrationConflict(WorktreeError):
    def __init__(self, task_key: str, files: list[str]):
        self.task_key = task_key
        self.files = files
        names = ", ".join(files) if files else "unknown files"
        super().__init__(f"Integration conflict in {task_key}: {names}")


def head_sha(worktree: Path) -> str | None:
    try:
        return _git(worktree, ["rev-parse", "HEAD"])
    except WorktreeError:
        return None


def task_branch(task: Task) -> str:
    return f"task/{task.key}-{task.id[:8]}"


def integration_branch(run: WorkflowRun) -> str:
    return f"integrate/{run.id[:8]}"


def worktree_path(project_id: str, run_id: str, name: str) -> Path:
    return WORKTREES_ROOT / project_id / run_id / name


def list_worktrees(repo: Path) -> list[tuple[Path, str | None]]:
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git worktree list failed").strip()
        raise WorktreeError(detail[:500])
    holders: list[tuple[Path, str | None]] = []
    current: Path | None = None
    branch: str | None = None
    for line in (result.stdout or "").splitlines():
        if line.startswith("worktree "):
            if current is not None:
                holders.append((current, branch))
            current = Path(line.split(" ", 1)[1])
            branch = None
        elif line.startswith("branch refs/heads/"):
            branch = line.split("refs/heads/", 1)[1]
        elif line == "detached":
            branch = None
    if current is not None:
        holders.append((current, branch))
    return holders


def release_clean_worktree(repo: Path, path: Path) -> None:
    if not path.exists():
        return
    if changed_files(path):
        raise WorktreeError("Worktree has uncommitted changes: " + str(path))
    result = subprocess.run(
        ["git", "worktree", "remove", str(path)],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git worktree remove failed").strip()
        raise WorktreeError(detail[:500])
    subprocess.run(
        ["git", "worktree", "prune"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def release_branch_checkout(repo: Path, branch: str, *, keep: Path | None = None) -> None:
    keep_resolved = keep.resolve() if keep is not None else None
    for path, checked_out in list_worktrees(repo):
        if checked_out != branch:
            continue
        if keep_resolved is not None and path.resolve() == keep_resolved:
            continue
        release_clean_worktree(repo, path)


def prepare_ticket_worktree(repo: Path, project_id: str, run_id: str, task_key: str, branch: str) -> Path:
    path = worktree_path(project_id, run_id, task_key)
    if path.is_dir() and (path / ".git").exists():
        return path
    release_branch_checkout(repo, branch, keep=path)
    if not _branch_exists(repo, branch):
        _git(repo, ["branch", branch, "develop"])
    path.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, ["worktree", "add", str(path), branch])
    return path


def release_ticket_worktree(repo: Path, project_id: str, run_id: str, task_key: str) -> None:
    path = worktree_path(project_id, run_id, task_key)
    if not path.exists():
        return
    release_clean_worktree(repo, path)


def _git(cwd: Path, args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git failed").strip()
        raise WorktreeError(detail[:1500])
    return (result.stdout or "").strip()


def _matches(rel: str, globs: list[str]) -> bool:
    rel = rel.replace("\\", "/")
    for pattern in globs:
        pattern = pattern.replace("\\", "/")
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
        elif fnmatch.fnmatch(rel, pattern):
            return True
    return False


def ownership_for(task: Task) -> list[str]:
    key = task.source_key or task.key
    if key in ("api_contract", "screen_contract"):
        return list(_ARCHITECT_GLOBS)
    if task.key == "integrate_fix" or key == "integrate_fix":
        return list(task.ownership_globs or [])
    return list(task.ownership_globs or [])


def ensure_project_repo(db: Session, project: Project) -> Path:
    binding = db.get(RepositoryBinding, project.id)
    if binding is None:
        ok, message = github_ready()
        if not ok:
            raise WorktreeError(message)
        try:
            owner, repo = _ensure_remote(_owner(), project)
        except PublishError as exc:
            raise WorktreeError(str(exc)) from exc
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
    local = REPOS_ROOT / project.id
    origin = binding.origin or "created"
    if origin == "uploaded" and not binding.remote_url:
        if not is_project_checkout(local):
            raise WorktreeError("Uploaded repository checkout is missing")
        return local
    connected = origin == "connected"
    try:
        if local.exists() and not is_project_checkout(local):
            clear_invalid_checkout(local)
    except PublishError as exc:
        raise WorktreeError(str(exc)) from exc
    if connected and not is_project_checkout(local):
        local.parent.mkdir(parents=True, exist_ok=True)
        _git_clone(binding.remote_url, local)
    try:
        ensure_develop_branch(
            project,
            binding.github_owner or "",
            binding.github_repo or "",
            binding.remote_url,
        )
    except PublishError as exc:
        raise WorktreeError(str(exc)) from exc
    if not is_project_checkout(local):
        local.parent.mkdir(parents=True, exist_ok=True)
        _git_clone(binding.remote_url, local)
    elif not connected:
        _ensure_local_repo(project, binding.github_owner or "", binding.github_repo or "", binding.remote_url)
    _git(local, ["fetch", "origin", "develop"])
    return local


def _git_clone(remote_url: str, local: Path) -> None:
    result = subprocess.run(
        ["git", "clone", "--branch", "develop", remote_url, str(local)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        if local.exists():
            shutil.rmtree(local, ignore_errors=True)
        detail = (result.stderr or result.stdout or "git clone failed").strip()
        raise WorktreeError(detail[:1500])


def _branch_exists(repo: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return result.returncode == 0


def prepare_task_worktree(db: Session, project: Project, run: WorkflowRun, task: Task) -> Path:
    repo = ensure_project_repo(db, project)
    branch = task_branch(task)
    path = worktree_path(project.id, run.id, task.key)
    if path.is_dir() and (path / ".git").exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    base = "develop"
    if task.key == "integrate_fix" and _branch_exists(repo, integration_branch(run)):
        base = integration_branch(run)
    lookup_key = task.source_key or task.key
    if task.source_key:
        original = next((item for item in run.tasks if item.key == task.source_key), None)
        if original and _branch_exists(repo, task_branch(original)):
            base = task_branch(original)
    parent_key = _BASE_TASK.get(lookup_key)
    if parent_key and base == "develop":
        parent = next((item for item in run.tasks if item.key == parent_key), None)
        if parent and _branch_exists(repo, task_branch(parent)):
            base = task_branch(parent)
    if _branch_exists(repo, branch):
        _git(repo, ["worktree", "add", str(path), branch])
    else:
        _git(repo, ["worktree", "add", "-b", branch, str(path), base])
    return path


def changed_files(worktree: Path) -> list[str]:
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=worktree,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git status failed").strip()
        raise WorktreeError(detail[:1500])
    files: list[str] = []
    for line in (result.stdout or "").splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].strip().replace("\\", "/")
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        files.append(rel)
    return files


def assert_ownership(task: Task, files: list[str]) -> None:
    globs = ownership_for(task)
    if not globs:
        return
    outside = [path for path in files if not _matches(path, globs)]
    if outside:
        raise WorktreeError("Path outside task ownership: " + ", ".join(outside[:8]))


def _merge_in_progress(worktree: Path) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"],
        cwd=worktree,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return result.returncode == 0


def commit_task(worktree: Path, task: Task) -> str | None:
    files = [
        path
        for path in changed_files(worktree)
        if ".pytest_cache/" not in path and "__pycache__/" not in path and "node_modules/" not in path
    ]
    if not files and not _merge_in_progress(worktree):
        return None
    if files:
        assert_ownership(task, files)
        _git(worktree, ["add", "--", *files])
    if _merge_in_progress(worktree):
        unresolved = _git(worktree, ["diff", "--name-only", "--diff-filter=U"])
        if unresolved:
            raise WorktreeError("Conflict markers remain: " + unresolved.replace("\n", ", "))
        _git(worktree, ["add", "-u"])
    _git(
        worktree,
        [
            "-c",
            "user.name=AppForge " + task.agent_key,
            "-c",
            "user.email=noreply@users.noreply.github.com",
            "commit",
            "-m",
            f"Update {task.key}\n\nTask: {task.id}",
        ],
    )
    return _git(worktree, ["rev-parse", "HEAD"])


def release_task_worktrees(repo: Path, project_id: str, run: WorkflowRun) -> None:
    for task in run.tasks:
        path = worktree_path(project_id, run.id, task.key)
        if not path.exists():
            continue
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )


def prepare_conflict_worktree(
    db: Session, project: Project, run: WorkflowRun, task: Task, conflict_key: str
) -> Path:
    """Leave the conflicting merge in the fix worktree so the developer can resolve it."""
    repo = ensure_project_repo(db, project)
    conflict_task = next((item for item in run.tasks if item.key == conflict_key), None)
    if conflict_task is None:
        raise WorktreeError(f"Conflict task {conflict_key} was not found")
    source = task_branch(conflict_task)
    path = worktree_path(project.id, run.id, task.key)
    if path.is_dir() and (path / ".git").exists() and _merge_in_progress(path):
        return path
    if path.exists():
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    branch = task_branch(task)
    base = integration_branch(run)
    if _branch_exists(repo, branch):
        _git(repo, ["branch", "-D", branch])
    _git(repo, ["worktree", "add", "-b", branch, str(path), base])
    result = subprocess.run(
        ["git", *_GIT_ID, "merge", "--no-edit", source],
        cwd=path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode == 0:
        return path
    if not _merge_in_progress(path):
        detail = (result.stderr or result.stdout or "conflict merge failed").strip()
        raise WorktreeError(detail[:1500])
    return path


def _conflict_files(cwd: Path) -> list[str]:
    result = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=U"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return [line.strip().replace("\\", "/") for line in (result.stdout or "").splitlines() if line.strip()]


def _abort_rebase(cwd: Path) -> None:
    subprocess.run(
        ["git", "rebase", "--abort"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def integrate_run(db: Session, project: Project, run: WorkflowRun) -> Path:
    repo = ensure_project_repo(db, project)
    branch = integration_branch(run)
    path = worktree_path(project.id, run.id, "integrate")
    release_task_worktrees(repo, project.id, run)
    if not (path.is_dir() and (path / ".git").exists()):
        path.parent.mkdir(parents=True, exist_ok=True)
        if _branch_exists(repo, branch):
            _git(repo, ["worktree", "add", str(path), branch])
        else:
            _git(repo, ["worktree", "add", "-b", branch, str(path), "develop"])
    else:
        _git(path, ["checkout", branch])
    _git(path, ["reset", "--hard", "develop"])

    fix = next((item for item in run.tasks if item.key == "integrate_fix"), None)
    ordered = sorted(run.tasks, key=lambda item: item.sort_order)
    for task in ordered:
        if task.key == "integrate_fix":
            continue
        if task.agent_key not in ("architect", "developer", "mobile_developer", "qa"):
            continue
        source = task_branch(task)
        if not _branch_exists(repo, source):
            continue
        _git(repo, ["checkout", source])
        result = subprocess.run(
            ["git", *_GIT_ID, "rebase", branch],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0:
            files = _conflict_files(repo)
            _abort_rebase(repo)
            same_conflict = fix is not None and fix.title == f"Resolve conflict in {task.key}"
            if (
                same_conflict
                and fix.status == "passed"
                and _branch_exists(repo, task_branch(fix))
            ):
                merged = subprocess.run(
                    ["git", *_GIT_ID, "merge", "--no-edit", task_branch(fix)],
                    cwd=path,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                if merged.returncode == 0:
                    continue
                subprocess.run(
                    ["git", "merge", "--abort"],
                    cwd=path,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
            raise IntegrationConflict(task.key, files)
        _git(path, ["merge", "--ff-only", source])
    if fix and fix.status == "passed" and _branch_exists(repo, task_branch(fix)):
        already = subprocess.run(
            ["git", "merge-base", "--is-ancestor", task_branch(fix), "HEAD"],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if already.returncode != 0:
            _git(path, [*_GIT_ID, "merge", "--no-edit", task_branch(fix)])
    return path
