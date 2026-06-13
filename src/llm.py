"""OpenAI-format chat-completions wrapper (OpenRouter, OpenAI, Ollama, etc.)."""
from __future__ import annotations

import json
import time
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_API_KEY_ENV = "OPENROUTER_API_KEY"
REQUEST_TIMEOUT = 120  # seconds
MAX_RETRIES = 3


def _mcp_schema_to_openai(tool: dict) -> dict:
    params = dict(tool.get("inputSchema", {}))
    params.pop("$schema", None)
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": params,
        },
    }


def tools_to_openai(mcp_tools: list[dict]) -> list[dict]:
    return [_mcp_schema_to_openai(t) for t in mcp_tools]


def chat(
    model: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    max_tokens: int | None = 8192,
) -> dict:
    """Send a chat-completions request. Returns the raw API response dict.

    Works with any OpenAI-format endpoint (OpenRouter, OpenAI, Ollama, etc.).
    Retries on 429/5xx, transport errors, and malformed responses up to
    MAX_RETRIES times with exponential backoff.

    max_tokens must be set when using OpenRouter: without it, the request is
    pre-authorized at the model's maximum output length, which 402s on
    high-completion-price models once remaining key credit drops below that
    reservation.
    """
    if not api_key:
        raise RuntimeError(
            f"API key is not set. Pass api_key= or set the appropriate environment variable."
        )

    url = base_url.rstrip("/") + "/chat/completions"

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    for attempt in range(MAX_RETRIES):
        try:
            resp = httpx.post(
                url,
                json=payload,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )
        except httpx.TransportError as e:
            # Covers timeouts, SSL resets, and dropped connections alike.
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(
                f"Request to {url} failed after {MAX_RETRIES} attempts: {e}"
            ) from e

        if resp.status_code in (429, 500, 502, 503, 504):
            deny = resp.headers.get("x-deny-reason", "")
            body_preview = resp.text[:300]
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(
                f"HTTP {resp.status_code} from {url} after {MAX_RETRIES} attempts. "
                f"deny-reason={deny!r} body={body_preview!r}"
            )

        if resp.status_code != 200:
            raise RuntimeError(
                f"HTTP {resp.status_code} from {url}: {resp.text[:500]}"
            )

        # Truncated bodies and 200s without choices happen on flaky providers;
        # both are retryable.
        try:
            data = resp.json()
        except json.JSONDecodeError as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(
                f"Malformed JSON response from {url} after {MAX_RETRIES} attempts"
            ) from e

        if not data.get("choices"):
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(
                f"Response from {url} missing 'choices' after {MAX_RETRIES} attempts: "
                f"{str(data)[:300]}"
            )

        return data

    raise RuntimeError("Exhausted retries")


def parse_tool_calls(message: dict) -> list[dict]:
    """Return list of {id, name, arguments (dict)} from a message with tool_calls.

    Handles malformed JSON argument strings — surfaces errors as a string so
    the runner can feed the error back to the model without crashing.
    """
    results = []
    for tc in message.get("tool_calls", []):
        fn = tc.get("function", {})
        name = fn.get("name", "")
        raw_args = fn.get("arguments", "{}")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except json.JSONDecodeError as e:
            args = {"_parse_error": str(e), "_raw": raw_args}
        results.append({
            "id": tc.get("id", ""),
            "name": name,
            "arguments": args,
        })
    return results
