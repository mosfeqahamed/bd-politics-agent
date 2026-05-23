import re
import uuid
from typing import Optional

import chromadb
from chromadb.config import Settings

from config import CHROMA_PATH, CHROMA_COLLECTION, CHUNK_SIZE_TOKENS, CHUNK_OVERLAP_TOKENS


_client: Optional[chromadb.PersistentClient] = None
_collection = None


def get_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=CHROMA_PATH,
            settings=Settings(anonymized_telemetry=False, allow_reset=False),
        )
    return _client


def get_collection():
    global _collection
    if _collection is None:
        client = get_client()
        _collection = client.get_or_create_collection(
            name=CHROMA_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


_SENTENCE_SPLIT = re.compile(r"(?<=[।.!?])\s+")


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def chunk_text(
    text: str,
    size_tokens: int = CHUNK_SIZE_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    if not sentences:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for sent in sentences:
        sent_tokens = _approx_tokens(sent)
        if current_tokens + sent_tokens > size_tokens and current:
            chunks.append(" ".join(current))
            if overlap_tokens > 0:
                kept: list[str] = []
                running = 0
                for s in reversed(current):
                    running += _approx_tokens(s)
                    kept.insert(0, s)
                    if running >= overlap_tokens:
                        break
                current = kept
                current_tokens = sum(_approx_tokens(s) for s in current)
            else:
                current = []
                current_tokens = 0
        current.append(sent)
        current_tokens += sent_tokens

    if current:
        chunks.append(" ".join(current))

    return chunks


def add_chunks(
    article_id: int,
    chunks: list[str],
    embeddings: list[list[float]],
    metadata_common: dict,
) -> list[str]:
    if not chunks:
        return []
    coll = get_collection()
    ids = [f"art-{article_id}-c{i}-{uuid.uuid4().hex[:8]}" for i in range(len(chunks))]
    metadatas = []
    for i, _ in enumerate(chunks):
        m = dict(metadata_common)
        m["article_id"] = article_id
        m["chunk_index"] = i
        metadatas.append(m)
    coll.add(ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas)
    return ids


def query(
    embedding: list[float],
    top_k: int = 10,
    where: Optional[dict] = None,
) -> list[dict]:
    coll = get_collection()
    res = coll.query(
        query_embeddings=[embedding],
        n_results=top_k,
        where=where or None,
    )
    out: list[dict] = []
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[]])[0]
    ids = res.get("ids", [[]])[0]
    for doc, meta, dist, _id in zip(docs, metas, dists, ids):
        out.append(
            {
                "id": _id,
                "text": doc,
                "metadata": meta or {},
                "score": 1.0 - float(dist) if dist is not None else 0.0,
            }
        )
    return out


def delete_by_ids(ids: list[str]) -> None:
    if not ids:
        return
    coll = get_collection()
    coll.delete(ids=ids)


def collection_count() -> int:
    return get_collection().count()
