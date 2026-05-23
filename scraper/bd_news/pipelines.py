import re
import logging
from datetime import datetime

from scrapy.exceptions import DropItem

from storage import db, vector_store, embedder, cache


logger = logging.getLogger(__name__)


_WS = re.compile(r"\s+")
_HTML_TAG = re.compile(r"<[^>]+>")
_BOILER_PATTERNS = [
    re.compile(r"(read more|আরও পড়ুন|সম্পর্কিত|related articles?)[\s:\-–]*$", re.IGNORECASE),
    re.compile(r"share (this|on)[^\n]*", re.IGNORECASE),
    re.compile(r"©[^\n]*$", re.MULTILINE),
]


def _clean_text(text: str) -> str:
    if not text:
        return ""
    text = _HTML_TAG.sub(" ", text)
    for pat in _BOILER_PATTERNS:
        text = pat.sub(" ", text)
    text = _WS.sub(" ", text).strip()
    return text


def _detect_language(text: str) -> str:
    bn_chars = sum(1 for c in text if "ঀ" <= c <= "৿")
    return "bn" if bn_chars > max(20, len(text) * 0.1) else "en"


def _parse_published(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    fmts = (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d, %Y",
    )
    for f in fmts:
        try:
            return datetime.strptime(s, f).replace(tzinfo=None)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return None


class CleanerPipeline:
    def open_spider(self, spider):
        db.init_db()

    def process_item(self, item, spider):
        item["title"] = _clean_text(item.get("title", ""))
        item["content"] = _clean_text(item.get("content", ""))
        if not item["title"]:
            spider.logger.info("DROP empty-title %s", item.get("url"))
            raise DropItem(f"Empty title: {item.get('url')}")
        if len(item["content"]) < 150:
            spider.logger.info(
                "DROP too-short (%d chars) %s",
                len(item["content"]),
                item.get("url"),
            )
            raise DropItem(f"Too-short article: {item.get('url')}")
        if not item.get("language"):
            item["language"] = _detect_language(item["content"])
        item["published_at"] = _parse_published(item.get("published_at"))
        return item


class DeduperPipeline:
    def process_item(self, item, spider):
        url = item["url"]
        if db.url_exists(url):
            spider.logger.info("DROP duplicate-url %s", url)
            raise DropItem(f"Duplicate URL: {url}")
        c_hash = db.content_hash(item["content"])
        if db.content_exists(c_hash):
            spider.logger.info("DROP duplicate-content %s", url)
            raise DropItem(f"Duplicate content for: {url}")
        item["_content_hash"] = c_hash
        return item


class DBWriterPipeline:
    def process_item(self, item, spider):
        article_id = db.insert_article(
            url=item["url"],
            source=item["source"],
            title=item["title"],
            content=item["content"],
            language=item["language"],
            published_at=item.get("published_at"),
            c_hash=item.get("_content_hash"),
        )
        item["_article_id"] = article_id
        return item


class ChunkEmbedPipeline:
    def process_item(self, item, spider):
        article_id = item["_article_id"]
        chunks = vector_store.chunk_text(item["content"])
        if not chunks:
            return item
        try:
            embeddings = embedder.embed_texts(chunks)
        except Exception as e:
            logger.warning("Embedding failed for article %s: %s", article_id, e)
            return item

        for text, vec in zip(chunks, embeddings):
            cache.set_embedding(text, vec)

        pub = item.get("published_at") if isinstance(item.get("published_at"), datetime) else None
        published_iso = pub.isoformat() if pub else ""
        published_ts = int(pub.timestamp()) if pub else 0
        chroma_ids = vector_store.add_chunks(
            article_id=article_id,
            chunks=chunks,
            embeddings=embeddings,
            metadata_common={
                "source": item["source"],
                "url": item["url"],
                "title": item["title"],
                "published_at": published_iso,
                "published_ts": published_ts,
                "language": item["language"],
            },
        )
        db.set_chroma_ids(article_id, chroma_ids)
        return item
