from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

_WINDOWS_DOCKER = Path(r"C:\Program Files\Docker\Docker\resources\bin\docker.exe")


def docker_executable() -> str | None:
    found = shutil.which("docker")
    if found:
        return found
    if _WINDOWS_DOCKER.is_file():
        return str(_WINDOWS_DOCKER)
    return None


def docker_env() -> dict[str, str]:
    env = os.environ.copy()
    exe = docker_executable()
    if exe:
        bindir = str(Path(exe).parent)
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    return env


def docker_available() -> tuple[bool, str]:
    exe = docker_executable()
    if not exe:
        return False, "Docker CLI not installed (pending P0 setup)."
    try:
        result = subprocess.run(
            [exe, "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=8,
            env=docker_env(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Docker engine not reachable: {exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "unknown error").strip()
        return False, f"Docker engine not reachable: {detail}"
    version = result.stdout.strip() or "unknown"
    return True, f"Docker engine reachable (server {version})."