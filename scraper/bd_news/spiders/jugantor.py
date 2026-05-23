import scrapy

from bd_news.spiders.base import BasePoliticsSpider


class JugantorSpider(BasePoliticsSpider):
    name = "jugantor"
    source_key = "jugantor"
    source_label = "Jugantor"
    language_default = "bn"
    allowed_domains = ["jugantor.com"]
    url_must_contain = ["/politics/"]
    url_must_not_contain = ["/video/", "/photo/"]

    async def start(self):
        yield scrapy.Request(
            "https://www.jugantor.com/news_sitemap.xml",
            callback=self.parse_sitemap,
        )
