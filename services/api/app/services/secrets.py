import keyring

SERVICE_NAME = "AppForgeAI"


def set_secret(name: str, value: str) -> None:
    keyring.set_password(SERVICE_NAME, name, value)


def get_secret(name: str) -> str | None:
    return keyring.get_password(SERVICE_NAME, name)


def has_secret(name: str) -> bool:
    return get_secret(name) is not None


def delete_secret(name: str) -> None:
    try:
        keyring.delete_password(SERVICE_NAME, name)
    except keyring.errors.PasswordDeleteError:
        pass