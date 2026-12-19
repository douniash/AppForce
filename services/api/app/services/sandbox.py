"""Run an allowlisted command in a one-shot project container. One mount: the project worktree at /workspace."""

from __future__ import annotations

import shlex
import time
from dataclasses import dataclass
from pathlib import Path

import subprocess

from app.services.docker_status import docker_env, docker_executable

_REPO_ROOT = Path(__file__).resolve().parents[4]  # services/api/app/services -> repo root
WORKSPACES_ROOT = _REPO_ROOT / "data" / "workspaces"

# Below the spec ceiling (4 CPU / 8 GB) so a first pull does not starve the host.
_CPUS = "2"
_MEMORY = "2g"
_PIDS = "256"
_OUTPUT_LIMIT = 200_000


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    command: list[str]
    image: str


def workspace_dir(project_id: str) -> Path:
    path = WORKSPACES_ROOT / project_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_if_missing(path: Path, content: str) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def prepare_workspace(
    project_id: str, task_key: str, root: Path | None = None
) -> tuple[str, str, list[list[str]]]:
    """Return image, container workdir, and argv list. Scaffold only files that are absent."""
    root = root or workspace_dir(project_id)
    if task_key in ("web_impl", "qa_web"):
        _write_if_missing(
            root / "apps" / "web" / "package.json",
            '{\n  "name": "web",\n  "private": true,\n'
            '  "scripts": { "test": "node -e \\"console.log(\'web sandbox ok\')\\"", "build": "node -e \\"console.log(\'web build ok\')\\"" }\n}\n',
        )
        commands: list[list[str]] = []
        package = root / "apps" / "web" / "package.json"
        text = package.read_text(encoding="utf-8") if package.is_file() else ""
        if '"dependencies"' in text or (root / "apps" / "web" / "package-lock.json").is_file():
            commands.append(["npm", "install"])
        commands.append(["npm", "test"])
        if '"build"' in text:
            commands.append(["npm", "run", "build"])
        return "node:22", "/workspace/apps/web", commands

    if task_key == "database":
        _write_if_missing(root / "db" / "requirements.txt", "pytest==8.3.4\n")
        _write_if_missing(
            root / "db" / "test_schema.py",
            "def test_schema_placeholder():\n    assert True\n",
        )
        return "python:3.12-slim", "/workspace/db", [
            ["pip", "install", "-r", "requirements.txt"],
            ["pytest"],
        ]

    _write_if_missing(root / "apps" / "api" / "requirements.txt", "pytest==8.3.4\n")
    _write_if_missing(
        root / "apps" / "api" / "tests" / "test_health.py",
        "def test_health_placeholder():\n    assert True\n",
    )
    return "python:3.12-slim", "/workspace/apps/api", [
        ["pip", "install", "-r", "requirements.txt"],
        ["pytest"],
    ]


def run_commands(
    *,
    project_id: str,
    image: str,
    workdir: str,
    commands: list[list[str]],
    timeout_seconds: int = 900,
    host_root: Path | None = None,
) -> SandboxResult:
    """Run the sequence in one container so installs survive into the test command."""
    script = " && ".join(shlex.join(command) for command in commands)
    return run_command(
        project_id=project_id,
        image=image,
        workdir=workdir,
        command=["sh", "-c", script],
        timeout_seconds=timeout_seconds,
        host_root=host_root,
    )


def run_command(
    *,
    project_id: str,
    image: str,
    workdir: str,
    command: list[str],
    timeout_seconds: int = 900,
    host_root: Path | None = None,
) -> SandboxResult:
    exe = docker_executable()
    if not exe:
        raise RuntimeError("sandbox_unavailable: Docker CLI not installed")
    host_workspace = host_root or workspace_dir(project_id)
    argv = [
        exe,
        "run",
        "--rm",
        f"--cpus={_CPUS}",
        f"--memory={_MEMORY}",
        f"--pids-limit={_PIDS}",
        "-e",
        "CI=true",
        "-e",
        "NEXT_TELEMETRY_DISABLED=1",
        "-v",
        f"{host_workspace}:/workspace",
        "-w",
        workdir,
        image,
        *command,
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=docker_env(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        duration = time.perf_counter() - started
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return SandboxResult(
            exit_code=124,
            stdout=stdout[-_OUTPUT_LIMIT:],
            stderr=(stderr + "\ncommand timed out")[-_OUTPUT_LIMIT:],
            duration_seconds=duration,
            command=command,
            image=image,
        )
    except OSError as exc:
        raise RuntimeError(f"sandbox_unavailable: {exc}") from exc

    duration = time.perf_counter() - started
    return SandboxResult(
        exit_code=completed.returncode,
        stdout=(completed.stdout or "")[-_OUTPUT_LIMIT:],
        stderr=(completed.stderr or "")[-_OUTPUT_LIMIT:],
        duration_seconds=duration,
        command=command,
        image=image,
    )

