from __future__ import annotations

import httpx

from app.config import settings
from app.services.secrets import get_secret


class GatewayError(Exception):
    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def resolve_model(model_class: str) -> str:
    mapping = {
        "planner": settings.planner_model,
        "coder": settings.coder_model,
        "cheap": settings.cheap_model,
    }
    return mapping.get(model_class, settings.cheap_model)


async def ping_anthropic_cheap() -> dict:
    api_key = get_secret("anthropic_api_key")
    if not api_key:
        raise GatewayError("missing_api_key", "Anthropic API key is not configured", 503)

    model = settings.cheap_model
    payload = {
        "model": model,
        "max_tokens": 16,
        "messages": [{"role": "user", "content": "Reply with exactly: pong"}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.anthropic_api_base}/v1/messages",
            json=payload,
            headers=headers,
        )

    if response.status_code >= 400:
        raise GatewayError(
            "provider_error",
            f"Anthropic returned HTTP {response.status_code}",
            response.status_code,
        )

    data = response.json()
    text_blocks = [
        block.get("text", "")
        for block in data.get("content", [])
        if block.get("type") == "text"
    ]
    return {
        "provider": "anthropic",
        "model": model,
        "ok": True,
        "reply": "".join(text_blocks).strip() or "(empty)",
    }


async def complete_anthropic(
    *,
    model_class: str,
    system: str,
    messages: list[dict[str, str]],
    max_tokens: int = 4096,
) -> str:
    api_key = get_secret("anthropic_api_key")
    if not api_key:
        raise GatewayError("missing_api_key", "Anthropic API key is not configured", 503)

    model = resolve_model(model_class)
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.anthropic_api_base}/v1/messages",
            json=payload,
            headers=headers,
        )

    if response.status_code >= 400:
        raise GatewayError(
            "provider_error",
            f"Anthropic returned HTTP {response.status_code}: {response.text[:300]}",
            response.status_code,
        )

    data = response.json()
    text_blocks = [
        block.get("text", "")
        for block in data.get("content", [])
        if block.get("type") == "text"
    ]
    return "".join(text_blocks).strip()