from app.services.docker_status import docker_available
from app.services.github_publish import github_ready


def docker_reachable() -> tuple[bool, str]:
    return docker_available()


def github_cli_configured() -> tuple[bool, str]:
    return github_ready()