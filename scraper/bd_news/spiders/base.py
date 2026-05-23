import json
import re
from urllib.parse import urljoin

import scrapy

from bd_news.items import ArticleItem
from storage import db


_INDEX_TAILS = re.compile(r"/politics/?(\?.*)?$")
_SITEMAP_LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.IGNORECASE)


def follow_if_new(spider, response, url: str, callback):
    if not url or url in spider._seen_urls:
        return None
    spider._seen_urls.add(url)
    if db.url_exists(url):
        return None
    return response.follow(url, callback=callback)


class BasePoliticsSpider(scrapy.Spider):
    source_key: str = ""
    source_label: str = ""
    language_default: str = "bn"
    start_urls: list[str] = []
    article_link_selectors: list[str] = []
    title_selector: str = ""
    body_selector: str = ""
    date_selector: str = ""
    url_must_contain: list[str] = ["/politics"]
    url_must_not_contain: list[str] = ["/video/", "/photo/", "/gallery/", "/multimedia/"]

    custom_settings = {
        "DEPTH_LIMIT": 2,
    }

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._seen_urls: set[str] = set()

    def parse(self, response):
        hrefs: list[str] = []
        for sel in self.article_link_selectors:
            hrefs.extend(response.css(sel).getall())
        hrefs.extend(response.css("a::attr(href)").getall())

        yielded = 0
        for href in hrefs:
            if not href:
                continue
            url = urljoin(response.url, href.strip())
            if self.url_must_contain and not any(p in url for p in self.url_must_contain):
                continue
            if self.url_must_not_contain and any(p in url for p in self.url_must_not_contain):
                continue
            if _INDEX_TAILS.search(url):
                continue
            req = follow_if_new(self, response, url, self.parse_article)
            if req is not None:
                yielded += 1
                yield req
        self.logger.info(
            "[index] %s -> %d new article URLs from %d candidates",
            response.url, yielded, len(hrefs),
        )

    def parse_sitemap(self, response):
        body = response.text
        urls = _SITEMAP_LOC_RE.findall(body)
        kept = 0
        for url in urls:
            if self.url_must_contain and not any(p in url for p in self.url_must_contain):
                continue
            if self.url_must_not_contain and any(p in url for p in self.url_must_not_contain):
                continue
            if _INDEX_TAILS.search(url):
                continue
            req = follow_if_new(self, response, url, self.parse_article)
            if req is not None:
                kept += 1
                yield req
        self.logger.info("[sitemap] %s -> %d kept of %d", response.url, kept, len(urls))

    def parse_quintype_collection(self, response):
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            self.logger.warning("Bad JSON from %s", response.url)
            return
        items = data.get("items") or []
        kept = 0
        for it in items:
            story = it.get("story") or it.get("item") or {}
            url = story.get("url")
            if not url:
                slug = story.get("slug")
                if slug:
                    url = urljoin(response.url, "/" + slug.lstrip("/"))
            if not url:
                continue
            req = follow_if_new(self, response, url, self.parse_article)
            if req is not None:
                kept += 1
                yield req
        self.logger.info("[quintype] %s -> %d kept of %d", response.url, kept, len(items))

    def _extract_title(self, response) -> str:
        candidates = [
            response.css('meta[property="og:title"]::attr(content)').get(),
            response.css('meta[name="twitter:title"]::attr(content)').get(),
            response.css("h1::text").get(),
        ]
        if self.title_selector:
            candidates.append(response.css(self.title_selector).get())
        candidates.append(response.css("title::text").get())
        for c in candidates:
            if c and c.strip():
                return c.strip()
        return ""

    def _extract_body(self, response) -> str:
        candidates: list[str] = []

        if self.body_selector:
            text = "\n".join(
                p.strip() for p in response.css(self.body_selector).getall() if p.strip()
            )
            if text:
                candidates.append(text)

        for sel in (
            '[itemprop="articleBody"] ::text',
            'article p ::text',
            'div.article-body p ::text',
            'div.story-content p ::text',
            'div.entry-content p ::text',
            'div[class*="story"] p ::text',
            'div[class*="article"] p ::text',
            'main p ::text',
        ):
            text = "\n".join(p.strip() for p in response.css(sel).getall() if p.strip())
            if text and len(text) > 80:
                candidates.append(text)

        og_desc = response.css('meta[property="og:description"]::attr(content)').get()
        if og_desc:
            candidates.append(og_desc.strip())

        if not candidates:
            return ""
        return max(candidates, key=len)

    def _extract_published(self, response):
        candidates = [
            response.css('meta[property="article:published_time"]::attr(content)').get(),
            response.css('meta[itemprop="datePublished"]::attr(content)').get(),
            response.css('meta[name="pubdate"]::attr(content)').get(),
            response.css('meta[name="date"]::attr(content)').get(),
            response.css("time::attr(datetime)").get(),
        ]
        if self.date_selector:
            candidates.append(response.css(self.date_selector).get())
        for c in candidates:
            if c and c.strip():
                return c.strip()
        return None

    def parse_article(self, response):
        try:
            title = self._extract_title(response)
            content = self._extract_body(response)
            published = self._extract_published(response)

            if not title:
                self.logger.info("No title extracted from %s", response.url)
                return
            if len(content) < 150:
                self.logger.info(
                    "Body too short (%d chars) on %s — selectors likely stale",
                    len(content),
                    response.url,
                )
                return

            item = ArticleItem()
            item["url"] = response.url
            item["source"] = self.source_label
            item["title"] = title
            item["content"] = content
            item["language"] = self.language_default
            item["published_at"] = published
            yield item
        except Exception as e:
            self.logger.warning("Failed parsing %s: %s", response.url, e)
