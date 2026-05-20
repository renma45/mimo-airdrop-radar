"""Thin async client for the Xiaomi MiMo OpenAI-compatible API.

Per docs at https://platform.xiaomimimo.com/#/docs/welcome , MiMo exposes an
OpenAI-compatible /v1/chat/completions endpoint. We use it directly without the
openai SDK to keep dependencies light and the request shape explicit.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


class MimoError(RuntimeError):
    pass


class MimoClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.xiaomimimo.com/v1",
        timeout: float = 30.0,
    ):
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> MimoClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, MimoError)),
        reraise=True,
    )
    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        thinking_budget: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call /v1/chat/completions and return the parsed response.

        Adds MiMo-specific `thinking_budget` field when provided. Falls back to
        plain OpenAI semantics otherwise.
        """
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if thinking_budget is not None:
            payload["thinking_budget"] = thinking_budget
        if response_format is not None:
            payload["response_format"] = response_format

        resp = await self._client.post("/chat/completions", json=payload)
        if resp.status_code >= 400:
            raise MimoError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    @staticmethod
    def extract_text(resp: dict[str, Any]) -> str:
        try:
            return resp["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as e:
            raise MimoError(f"unexpected response shape: {e}") from e

    @staticmethod
    def extract_json(resp: dict[str, Any]) -> dict[str, Any]:
        text = MimoClient.extract_text(resp).strip()
        # Tolerate ```json ... ``` fences
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        return json.loads(text)

    @staticmethod
    def tokens_used(resp: dict[str, Any]) -> int:
        return int(resp.get("usage", {}).get("total_tokens", 0))
