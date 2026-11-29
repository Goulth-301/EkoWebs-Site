"""Talks to Google Gemini over HTTPS (no extra library). The key comes from GEMINI_API_KEY."""
import http.client
import json
import logging
import os
import time

from src.app.net import tls_context

log = logging.getLogger("uvicorn.error")


class LLMUnavailable(Exception):
    """The model could not be used (no key, network, quota, blocked answer...)."""


class GeminiClient:
    def __init__(self, api_key: str, model: str, timeout: float = 40):
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def generate(self, system: str, contents: list[dict], declarations: list[dict]) -> dict:
        """Send the conversation, return the model's reply as a `content` dict."""
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400},
        })
        started = time.monotonic()
        conn = http.client.HTTPSConnection("generativelanguage.googleapis.com", timeout=self.timeout,
                                           context=tls_context())
        try:
            conn.request("POST", f"/v1beta/models/{self.model}:generateContent", body,
                         {"Content-Type": "application/json", "x-goog-api-key": self.api_key})
            response = conn.getresponse()
            data = response.read(1_000_000)
        except (OSError, http.client.HTTPException) as exc:
            log.warning("AGENT model call failed after %.1fs (%s)", time.monotonic() - started, type(exc).__name__)
            raise LLMUnavailable(f"network {type(exc).__name__}") from exc
        finally:
            conn.close()
        log.info("AGENT model call http=%s took %.1fs", response.status, time.monotonic() - started)
        if response.status != 200:
            raise LLMUnavailable(f"http {response.status}")
        try:
            return json.loads(data)["candidates"][0]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable("empty or blocked answer") from exc


def get_client() -> GeminiClient | None:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        return None
    try:
        timeout = min(max(float(os.environ.get("GEMINI_TIMEOUT", "40")), 5), 90)
    except ValueError:
        timeout = 40
    return GeminiClient(key, os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"), timeout)


def extract(content: dict) -> tuple[str, list[dict]]:
    """Split a model reply into its text and its tool calls."""
    text, calls = [], []
    for part in content.get("parts", []):
        if "functionCall" in part:
            calls.append(part["functionCall"])
        elif "text" in part and not part.get("thought"):
            text.append(part["text"])
    return "".join(text).strip(), calls
