import shutil
import subprocess


def docker_reachable() -> tuple[bool, str]:
    docker = shutil.which("docker")
    if not docker:
        return False, "Docker CLI not installed"
    try:
        result = subprocess.run(
            [docker, "info"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Docker timed out"
    if result.returncode != 0:
        hint = (result.stderr or result.stdout or "").strip().split("\n")[0]
        return False, hint or "Docker daemon not running"
    return True, "Docker is reachable"


def github_cli_configured() -> tuple[bool, str]:
    gh = shutil.which("gh")
    if not gh:
        return False, "GitHub CLI not installed"
    try:
        result = subprocess.run(
            [gh, "auth", "status"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "gh auth status timed out"
    if result.returncode != 0:
        return False, "Not logged in to GitHub"
    return True, "GitHub CLI authenticated"