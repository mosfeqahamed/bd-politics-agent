import json
import sqlite3
import hashlib
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Optional, Iterable

from config import SQLITE_PATH


SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT UNIQUE NOT NULL,
    url_hash      TEXT UNIQUE NOT NULL,
    content_hash  TEXT NOT NULL,
    source        TEXT NOT NULL,
    title         TEXT NOT NULL,
    content       TEXT NOT NULL,
    language      TEXT NOT NULL,
    published_at  TIMESTAMP,
    scraped_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    chroma_ids    TEXT
);

CREATE INDEX IF NOT EXISTS idx_source ON articles(source);
CREATE INDEX IF NOT EXISTS idx_published_at ON articles(published_at);
CREATE INDEX IF NOT EXISTS idx_language ON articles(language);
CREATE INDEX IF NOT EXISTS idx_content_hash ON articles(content_hash);
"""


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def connect():
    conn = sqlite3.connect(SQLITE_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def url_exists(url: str) -> bool:
    h = url_hash(url)
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM articles WHERE url_hash = ? LIMIT 1", (h,)
        ).fetchone()
    return row is not None


def content_exists(c_hash: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM articles WHERE content_hash = ? LIMIT 1", (c_hash,)
        ).fetchone()
    return row is not None


def insert_article(
    url: str,
    source: str,
    title: str,
    content: str,
    language: str,
    published_at: Optional[datetime],
    c_hash: Optional[str] = None,
) -> int:
    u_hash = url_hash(url)
    ch = c_hash or content_hash(content)
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO articles
                (url, url_hash, content_hash, source, title, content,
                 language, published_at, chroma_ids)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (url, u_hash, ch, source, title, content, language, published_at, "[]"),
        )
        return cur.lastrowid


def set_chroma_ids(article_id: int, chroma_ids: list[str]) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE articles SET chroma_ids = ? WHERE id = ?",
            (json.dumps(chroma_ids), article_id),
        )


def get_article(article_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM articles WHERE id = ?", (article_id,)
        ).fetchone()
    return dict(row) if row else None


def get_articles_by_ids(ids: Iterable[int]) -> list[dict]:
    ids = list(ids)
    if not ids:
        return []
    placeholders = ",".join("?" * len(ids))
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM articles WHERE id IN ({placeholders})", ids
        ).fetchall()
    return [dict(r) for r in rows]


def count_by_source() -> dict[str, int]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT source, COUNT(*) AS n FROM articles GROUP BY source"
        ).fetchall()
    return {r["source"]: r["n"] for r in rows}


def total_count() -> int:
    with connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()
    return int(row["n"]) if row else 0


def last_scraped_at() -> Optional[datetime]:
    with connect() as conn:
        row = conn.execute(
            "SELECT MAX(scraped_at) AS m FROM articles"
        ).fetchone()
    if row and row["m"]:
        try:
            return datetime.fromisoformat(str(row["m"]))
        except ValueError:
            return None
    return None


def articles_older_than(days: int) -> list[dict]:
    cutoff = datetime.utcnow() - timedelta(days=days)
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, chroma_ids FROM articles WHERE published_at IS NOT NULL AND published_at < ?",
            (cutoff,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_articles(ids: Iterable[int]) -> int:
    ids = list(ids)
    if not ids:
        return 0
    placeholders = ",".join("?" * len(ids))
    with connect() as conn:
        cur = conn.execute(
            f"DELETE FROM articles WHERE id IN ({placeholders})", ids
        )
        return cur.rowcount
