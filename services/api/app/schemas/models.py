from pydantic import BaseModel


class ModelClassOut(BaseModel):
    name: str
    primary_model: str
    fallback_model: str


class ModelsOut(BaseModel):
    primary_provider: str
    fallback_provider: str
    classes: list[ModelClassOut]
    anthropic_api_key_set: bool
    openai_api_key_set: bool


class PingOut(BaseModel):
    provider: str
    model: str
    ok: bool
    reply: str


class SecretPut(BaseModel):
    value: str


class PlatformStatusOut(BaseModel):
    database: str
    docker_ok: bool
    docker_message: str
    github_ok: bool
    github_message: str
    owner_email: str