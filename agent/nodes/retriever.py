import hashlib
import json
import logging
from datetime import datetime
from typing import Optional

from agent.state import AgentState
from storage import cache, embedder, vector_store
from config import RETRIEVAL_TOP_K, RETRIEVAL_MAX_PER_SOURCE


logger = logging.getLogger(__name__)


def _to_epoch(value: str) -> Optional[int]:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except (ValueError, AttributeError):
        return None


def _build_where(state: AgentState) -> Optional[dict]:
    clauses: list[dict] = []
    df = state.get("date_filter") or {}
    start_ts = _to_epoch(df.get("start", ""))
    end_ts = _to_epoch(df.get("end", ""))
    if start_ts is not None:
        clauses.append({"published_ts": {"$gte": start_ts}})
    if end_ts is not None:
        clauses.append({"published_ts": {"$lte": end_ts}})
    sf = state.get("source_filter")
    if sf:
        clauses.append({"source": {"$in": list(sf)}})
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _diversify(chunks: list[dict], max_per_source: int) -> list[dict]:
    by_source: dict[str, int] = {}
    out: list[dict] = []
    for c in chunks:
        src = c.get("metadata", {}).get("source", "unknown")
        if by_source.get(src, 0) >= max_per_source:
            continue
        out.append(c)
        by_source[src] = by_source.get(src, 0) + 1
    return out


def _cache_key(state: AgentState) -> str:
    payload = {
        "q": state["question"],
        "date_filter": state.get("date_filter"),
        "source_filter": state.get("source_filter"),
        "top_k": RETRIEVAL_TOP_K,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def retriever_node(state: AgentState) -> AgentState:
    question = state["question"]

    cache_key = f"retrieve:{_cache_key(state)}"
    cli = cache.get_client()
    if cli:
        try:
            raw = cli.get(cache_key)
            if raw:
                cached = json.loads(raw)
                return {**state, "retrieved_chunks": cached}
        except Exception as e:
            logger.warning("Retriever cache get failed: %s", e)

    vec = cache.get_embedding(question)
    if vec is None:
        vec = embedder.embed_text(question)
        cache.set_embedding(question, vec)

    where = _build_where(state)
    try:
        results = vector_store.query(
            embedding=vec, top_k=RETRIEVAL_TOP_K * 2, where=where
        )
    except Exception as e:
        logger.warning("Chroma query failed, retrying without where: %s", e)
        results = vector_store.query(embedding=vec, top_k=RETRIEVAL_TOP_K * 2)

    results.sort(key=lambda c: c.get("score", 0.0), reverse=True)
    diverse = _diversify(results, RETRIEVAL_MAX_PER_SOURCE)[:RETRIEVAL_TOP_K]

    if cli:
        try:
            cli.setex(cache_key, 3600, json.dumps(diverse))
        except Exception as e:
            logger.warning("Retriever cache set failed: %s", e)

    return {**state, "retrieved_chunks": diverse}
