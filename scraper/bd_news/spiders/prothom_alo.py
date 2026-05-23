import scrapy

from bd_news.spiders.base import BasePoliticsSpider


class ProthomAloSpider(BasePoliticsSpider):
    name = "prothom_alo"
    source_key = "prothom_alo"
    source_label = "Prothom Alo"
    language_default = "bn"
    allowed_domains = ["prothomalo.com", "en.prothomalo.com"]
    url_must_contain = ["/politics/"]
    url_must_not_contain = ["/video/", "/photo/", "/gallery/"]

    async def start(self):
        for offset in (0, 20, 40, 60, 80):
            url = (
                "https://www.prothomalo.com/api/v1/collections/politics"
                f"?limit=20&offset={offset}"
            )
            yield scrapy.Request(url, callback=self.parse_quintype_collection)

    def parse_article(self, response):
        self.language_default = "en" if "en.prothomalo.com" in response.url else "bn"
        yield from super().parse_article(response)
