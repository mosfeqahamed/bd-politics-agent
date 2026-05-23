import json
import logging
from typing import Iterator, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL


logger = logging.getLogger(__name__)


class DeepSeekError(Exception):
    pass


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((httpx.HTTPError, DeepSeekError)),
)
def chat(
    messages: list[dict],
    temperature: float = 0.2,
    max_tokens: int = 1500,
    response_format: Optional[dict] = None,
) -> str:
    if not DEEPSEEK_API_KEY:
        raise DeepSeekError("DEEPSEEK_API_KEY is not configured")
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if response_format:
        payload["response_format"] = response_format

    with httpx.Client(timeout=60.0) as client:
        r = client.post(
            f"{DEEPSEEK_BASE_URL}/chat/completions",
            headers=_headers(),
            json=payload,
        )
        if r.status_code >= 500:
            raise DeepSeekError(f"DeepSeek 5xx: {r.status_code} {r.text[:200]}")
        if r.status_code >= 400:
            raise DeepSeekError(f"DeepSeek error: {r.status_code} {r.text[:200]}")
        data = r.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as e:
        raise DeepSeekError(f"Unexpected response: {e}: {data}") from e


def stream_chat(
    messages: list[dict],
    temperature: float = 0.2,
    max_tokens: int = 1500,
) -> Iterator[str]:
    if not DEEPSEEK_API_KEY:
        raise DeepSeekError("DEEPSEEK_API_KEY is not configured")
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    with httpx.Client(timeout=None) as client:
        with client.stream(
            "POST",
            f"{DEEPSEEK_BASE_URL}/chat/completions",
            headers=_headers(),
            json=payload,
        ) as r:
            if r.status_code >= 400:
                raise DeepSeekError(f"DeepSeek error: {r.status_code}")
            for line in r.iter_lines():
                if not line:
                    continue
                if line.startswith("data: "):
                    line = line[6:]
                if line.strip() == "[DONE]":
                    return
                try:
                    chunk = json.loads(line)
                    delta = chunk["choices"][0].get("delta", {})
                    piece = delta.get("content")
                    if piece:
                        yield piece
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue


def chat_json(messages: list[dict], temperature: float = 0.0) -> dict:
    raw = chat(messages, temperature=temperature, response_format={"type": "json_object"})
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                pass
        raise DeepSeekError(f"Failed to parse JSON response: {raw[:200]}")
