import hashlib
import json
import logging
from typing import Optional

import redis

from config import REDIS_URL, LLM_CACHE_TTL_SECONDS, BRIEFING_CACHE_TTL_SECONDS


logger = logging.getLogger(__name__)

_client: Optional[redis.Redis] = None
_unavailable = False


def get_client() -> Optional[redis.Redis]:
    global _client, _unavailable
    if _unavailable:
        return None
    if _client is None:
        try:
            _client = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=2)
            _client.ping()
        except Exception as e:
            logger.warning("Redis unavailable, caching disabled: %s", e)
            _unavailable = True
            _client = None
    return _client


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_llm(prompt: str) -> Optional[dict]:
    cli = get_client()
    if not cli:
        return None
    try:
        raw = cli.get(f"llm:{_sha(prompt)}")
        if raw:
            return json.loads(raw)
    except Exception as e:
        logger.warning("Redis get_llm failed: %s", e)
    return None


def set_llm(prompt: str, value: dict) -> None:
    cli = get_client()
    if not cli:
        return
    try:
        cli.setex(f"llm:{_sha(prompt)}", LLM_CACHE_TTL_SECONDS, json.dumps(value))
    except Exception as e:
        logger.warning("Redis set_llm failed: %s", e)


def get_embedding(text: str) -> Optional[list[float]]:
    cli = get_client()
    if not cli:
        return None
    try:
        raw = cli.get(f"emb:{_sha(text)}")
        if raw:
            return json.loads(raw)
    except Exception as e:
        logger.warning("Redis get_embedding failed: %s", e)
    return None


def set_embedding(text: str, vector: list[float]) -> None:
    cli = get_client()
    if not cli:
        return
    try:
        cli.set(f"emb:{_sha(text)}", json.dumps(vector))
    except Exception as e:
        logger.warning("Redis set_embedding failed: %s", e)


def get_briefing(date_iso: str) -> Optional[str]:
    cli = get_client()
    if not cli:
        return None
    try:
        return cli.get(f"briefing:{date_iso}")
    except Exception as e:
        logger.warning("Redis get_briefing failed: %s", e)
        return None


def set_briefing(date_iso: str, text: str) -> None:
    cli = get_client()
    if not cli:
        return
    try:
        cli.setex(f"briefing:{date_iso}", BRIEFING_CACHE_TTL_SECONDS, text)
    except Exception as e:
        logger.warning("Redis set_briefing failed: %s", e)


def stats() -> dict:
    cli = get_client()
    if not cli:
        return {"available": False}
    try:
        info = cli.info(section="stats")
        memory = cli.info(section="memory")
        return {
            "available": True,
            "hits": int(info.get("keyspace_hits", 0)),
            "misses": int(info.get("keyspace_misses", 0)),
            "size_bytes": int(memory.get("used_memory", 0)),
        }
    except Exception as e:
        logger.warning("Redis stats failed: %s", e)
        return {"available": False}
