from __future__ import annotations

import json
from collections.abc import AsyncIterator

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
    timeout_seconds: float = 180.0,
    usage_out: dict | None = None,
    model: str | None = None,
) -> str:
    api_key = get_secret("anthropic_api_key")
    if not api_key:
        raise GatewayError("missing_api_key", "Anthropic API key is not configured", 503)

    model = model or resolve_model(model_class)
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

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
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
    if usage_out is not None:
        usage = data.get("usage", {})
        usage_out.update(
            {
                "model": model,
                "input_tokens": int(usage.get("input_tokens", 0)),
                "output_tokens": int(usage.get("output_tokens", 0)),
                "cache_read_tokens": int(usage.get("cache_read_input_tokens", 0)),
                "cache_write_tokens": int(usage.get("cache_creation_input_tokens", 0)),
            }
        )
    text_blocks = [
        block.get("text", "")
        for block in data.get("content", [])
        if block.get("type") == "text"
    ]
    return "".join(text_blocks).strip()


async def stream_anthropic(
    *,
    model_class: str,
    system: str,
    messages: list[dict[str, str]],
    max_tokens: int = 8192,
    usage_out: dict | None = None,
) -> AsyncIterator[str]:
    api_key = get_secret("anthropic_api_key")
    if not api_key:
        raise GatewayError("missing_api_key", "Anthropic API key is not configured", 503)

    model = resolve_model(model_class)
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
        "stream": True,
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=180.0) as client:
        async with client.stream(
            "POST",
            f"{settings.anthropic_api_base}/v1/messages",
            json=payload,
            headers=headers,
        ) as response:
            if response.status_code >= 400:
                body = (await response.aread()).decode("utf-8", errors="replace")
                raise GatewayError(
                    "provider_error",
                    f"Anthropic returned HTTP {response.status_code}: {body[:300]}",
                    response.status_code,
                )

            event_name: str | None = None
            input_tokens = 0
            output_tokens = 0
            cache_read = 0
            cache_write = 0
            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                    continue
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str:
                    continue
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                if event_name == "message_start":
                    msg = data.get("message", {})
                    u = msg.get("usage", {})
                    input_tokens = int(u.get("input_tokens", 0) or input_tokens)
                if event_name == "message_delta":
                    u = data.get("usage", {})
                    if u.get("output_tokens") is not None:
                        output_tokens = int(u["output_tokens"])
                if event_name == "content_block_delta":
                    delta = data.get("delta", {})
                    if delta.get("type") == "text_delta":
                        text = delta.get("text", "")
                        if text:
                            yield text
            if usage_out is not None:
                usage_out.update(
                    {
                        "model": model,
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "cache_read_tokens": cache_read,
                        "cache_write_tokens": cache_write,
                    }
                )