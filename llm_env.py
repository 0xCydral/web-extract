"""Minimal OpenAI-compatible chat client configured only by environment variables."""
from __future__ import annotations

import os

import requests


class LLMError(RuntimeError):
    """The endpoint configuration or chat request failed."""


class LLMClient:
    """Call one chat-completions endpoint without loading local configuration files."""

    def __init__(self, base_url: str, model: str, api_key: str = "", *, timeout: float = 500):
        base_url = base_url.strip().rstrip("/")
        if not base_url.startswith(("http://", "https://")):
            raise LLMError("LLM_BASE_URL must start with http:// or https://")
        if not model.strip():
            raise LLMError("LLM_MODEL is required")
        self.url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
        self.model = model.strip()
        self.credential = api_key.strip()
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "LLMClient":
        base_url = os.environ.get("LLM_BASE_URL", "").strip()
        model = os.environ.get("LLM_MODEL", "").strip()
        if not base_url:
            raise LLMError("LLM_BASE_URL is required")
        if not model:
            raise LLMError("LLM_MODEL is required")
        return cls(base_url, model, os.environ.get("LLM_API_KEY", ""))

    def chat(self, messages: list[dict[str, str]], *, max_tokens: int = 4000,
             timeout: float | None = None) -> str:
        headers = {"Content-Type": "application/json"}
        if self.credential:
            headers["Authorization"] = f"Bearer {self.credential}"
        payload = {"model": self.model, "messages": messages, "max_tokens": max_tokens}
        try:
            response = requests.post(self.url, headers=headers, json=payload,
                                     timeout=self.timeout if timeout is None else timeout)
        except requests.RequestException as exc:
            raise LLMError(f"chat request failed: {exc}") from exc
        if response.status_code != 200:
            raise LLMError(f"chat endpoint returned HTTP {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("chat endpoint returned an invalid response") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("chat endpoint returned an empty response")
        return content
