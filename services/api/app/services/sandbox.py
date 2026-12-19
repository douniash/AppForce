"""Run an allowlisted command in a one-shot project container. One mount: the project worktree at /workspace."""

from __future__ import annotations

import re
import shlex
import time
from dataclasses import dataclass
from pathlib import Path

import subprocess

from app.services.docker_status import docker_env, docker_executable

_REPO_ROOT = Path(__file__).resolve().parents[4]  # services/api/app/services -> repo root
WORKSPACES_ROOT = _REPO_ROOT / "data" / "workspaces"
MOBILE_DOCKERFILE = _REPO_ROOT / "sandboxes" / "mobile-maui" / "Dockerfile"
MOBILE_IMAGE = "appforge-mobile-maui:8.0"
_MOBILE_TFM = {
    "android": "net8.0-android",
    "windows": "net8.0-windows",
}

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


def ensure_mobile_image() -> str:
    """Build the pinned MAUI Android image from the .NET 8 SDK when it is missing."""
    from app.services.docker_status import docker_executable

    exe = docker_executable()
    if not exe:
        raise RuntimeError("sandbox_unavailable: Docker CLI not installed")
    inspect = subprocess.run(
        [exe, "image", "inspect", MOBILE_IMAGE],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspect.returncode == 0:
        return MOBILE_IMAGE
    built = subprocess.run(
        [exe, "build", "-t", MOBILE_IMAGE, "-f", str(MOBILE_DOCKERFILE), str(MOBILE_DOCKERFILE.parent)],
        capture_output=True,
        text=True,
        check=False,
    )
    if built.returncode != 0:
        detail = (built.stderr or built.stdout or "mobile image build failed").strip()
        raise RuntimeError(detail[-1500:])
    return MOBILE_IMAGE


def scaffold_mobile_project(root: Path, target: str | None) -> None:
    """Create a MAUI app and a small test project when apps/mobile has no csproj."""
    mobile_root = root / "apps" / "mobile"
    if mobile_root.is_dir() and any(mobile_root.rglob("*.csproj")):
        return
    image = ensure_mobile_image()
    mobile_root.mkdir(parents=True, exist_ok=True)
    tfm = mobile_tfm(target)
    script = (
        "dotnet new maui -n MobileApp -o /workspace/apps/mobile --force && "
        "dotnet new xunit -n MobileApp.Tests -o /workspace/apps/mobile/MobileApp.Tests --force"
    )
    result = run_command(
        project_id="mobile-scaffold",
        image=image,
        workdir="/workspace",
        command=["sh", "-c", script],
        timeout_seconds=300,
        host_root=root,
    )
    if result.exit_code != 0:
        detail = (result.stderr or result.stdout or "maui scaffold failed").strip()
        raise RuntimeError(detail[-1500:])
    csproj = next(mobile_root.glob("*.csproj"), None)
    if csproj is not None:
        text = csproj.read_text(encoding="utf-8")
        text = re.sub(
            r"<TargetFrameworks>.*?</TargetFrameworks>",
            f"<TargetFrameworks>{tfm}</TargetFrameworks>",
            text,
            count=1,
            flags=re.DOTALL,
        )
        if "MobileApp.Tests" not in text:
            text = text.replace(
                "</Project>",
                "  <PropertyGroup>\n"
                "    <DefaultItemExcludes>$(DefaultItemExcludes);MobileApp.Tests/**</DefaultItemExcludes>\n"
                "  </PropertyGroup>\n"
                "</Project>",
            )
        csproj.write_text(text, encoding="utf-8")


def mobile_tfm(target: str | None) -> str:
    key = (target or "android").strip().lower()
    if key not in _MOBILE_TFM:
        raise RuntimeError(f"Unsupported mobile target: {target}")
    return _MOBILE_TFM[key]


def prepare_workspace(
    project_id: str,
    task_key: str,
    root: Path | None = None,
    *,
    mobile_target: str | None = None,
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

    if task_key in ("mobile_impl", "qa_mobile"):
        tfm = mobile_tfm(mobile_target)
        mobile_root = root / "apps" / "mobile"
        projects = sorted(mobile_root.rglob("*.csproj")) if mobile_root.is_dir() else []
        if not projects:
            raise RuntimeError("apps/mobile has no MAUI project")
        app_project = next(
            (path for path in projects if "test" not in path.name.lower()),
            projects[0],
        )
        test_project = next((path for path in projects if "test" in path.name.lower()), None)
        app_file = app_project.relative_to(root).as_posix()
        commands = [["dotnet", "restore", app_file]]
        if test_project is not None:
            commands.append(["dotnet", "test", test_project.relative_to(root).as_posix(), "--nologo"])
        commands.append(["dotnet", "build", app_file, "-f", tfm, "--no-restore"])
        return ensure_mobile_image(), "/workspace", commands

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

