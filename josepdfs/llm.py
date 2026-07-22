"""Minimal client for a local, OpenAI-compatible LLM (e.g. Ollama).

Fully generic: the engine provides no prompts. Domains build their own messages
and call `chat()`. Credentials/endpoint come from the environment:
    LLM_BASE_URL  (default http://localhost:11434/v1)
    LLM_MODEL     (default qwen2.5:14b-instruct)
    LLM_TIMEOUT   (seconds, default 300)
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

import requests


def _base_url() -> str:
    return os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")


def _model(model: Optional[str]) -> str:
    return model or os.environ.get("LLM_MODEL", "qwen2.5:14b-instruct")


def _timeout() -> int:
    return int(os.environ.get("LLM_TIMEOUT", "300"))


def extract_json(text: str) -> Dict[str, Any]:
    """Pull the first balanced JSON object out of a model response."""
    s = text[text.find("{"): text.rfind("}") + 1]
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        return {}


def chat(messages: List[Dict[str, str]], model: Optional[str] = None,
         json_mode: bool = True, retries: int = 3) -> Dict[str, Any]:
    """Send a chat completion and return parsed JSON (``{}`` on failure).

    Uses the Ollama native endpoint when the base URL points at :11434,
    otherwise the OpenAI-compatible ``/chat/completions`` route.
    """
    base = _base_url()
    is_ollama = "11434" in base or os.environ.get("LLM_BACKEND") == "ollama"
    host = base[:-3] if base.endswith("/v1") else base
    last = None
    for _ in range(retries):
        try:
            if is_ollama:
                body: Dict[str, Any] = {
                    "model": _model(model), "messages": messages,
                    "stream": False, "options": {"temperature": 0, "num_ctx": 8192}}
                if json_mode:
                    body["format"] = "json"
                r = requests.post(f"{host}/api/chat", json=body, timeout=_timeout())
                r.raise_for_status()
                content = r.json()["message"]["content"]
            else:
                body = {"model": _model(model), "messages": messages,
                        "temperature": 0, "stream": False}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                r = requests.post(f"{base}/chat/completions", json=body,
                                  timeout=_timeout())
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
            return extract_json(content)
        except Exception as e:  # noqa: BLE001
            last = e
    if last:
        raise last
    return {}
