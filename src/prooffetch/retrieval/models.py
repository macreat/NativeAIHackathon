"""Model backends. The agent needs one method:

    complete(prompt, system, max_tokens) -> str

- "gemini": Google AI Studio (GEMINI_API_KEY), the hosted default.
- "ollama": a local Ollama server, for offline use and development.

PROOFFETCH_MODEL picks one; without it, Gemini is used when GEMINI_API_KEY is
set and Ollama otherwise.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read(500).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {e.code} from {url.split('?')[0]}: {detail}") from None


class Gemini:
    name = "gemini"

    def __init__(self):
        self.key = os.environ.get("GEMINI_API_KEY", "")
        if not self.key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        self.model = os.environ.get("PROOFFETCH_GEMINI_MODEL", "gemini-2.5-flash")
        self.url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"

    def complete(self, prompt: str, system: str = "", max_tokens: int = 200, timeout: float = 30) -> str:
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens, "responseMimeType": "application/json"},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        out = _post(self.url, body, {"x-goog-api-key": self.key}, timeout)
        parts = (out.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()


class Ollama:
    name = "ollama"

    def __init__(self):
        host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        self.host = host if host.startswith("http") else "http://" + host
        self.model = os.environ.get("PROOFFETCH_OLLAMA_MODEL", "qwen3-vl:4b-instruct")

    def complete(self, prompt: str, system: str = "", max_tokens: int = 200, timeout: float = 120) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": self.model, "messages": messages, "stream": False, "think": False, "keep_alive": "30m",
                "format": "json", "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 8192}}
        return (_post(self.host + "/api/chat", body, {}, timeout).get("message", {}).get("content") or "").strip()


def load():
    kind = os.environ.get("PROOFFETCH_MODEL", "").lower() or ("gemini" if os.environ.get("GEMINI_API_KEY") else "ollama")
    if kind == "gemini":
        return Gemini()
    if kind == "ollama":
        return Ollama()
    raise RuntimeError(f"unknown PROOFFETCH_MODEL {kind!r} (use gemini or ollama)")
