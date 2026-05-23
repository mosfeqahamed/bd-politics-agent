from bd_news.spiders.base import BasePoliticsSpider


class BDNews24Spider(BasePoliticsSpider):
    name = "bdnews24"
    source_key = "bdnews24"
    source_label = "BDNews24"
    language_default = "bn"
    allowed_domains = ["bdnews24.com", "bangla.bdnews24.com"]

    async def start(self):
        self.logger.warning(
            "BDNews24 blocks crawlers behind Cloudflare; skipping. "
            "Re-enable by implementing a JS-rendering middleware (e.g. Playwright)."
        )
        return
        yield  # noqa: keep this an async generator
