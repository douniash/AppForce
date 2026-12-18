import shutil
import subprocess

from app.services.docker_status import docker_available


def docker_reachable() -> tuple[bool, str]:
    return docker_available()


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