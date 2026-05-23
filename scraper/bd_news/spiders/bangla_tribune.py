import scrapy

from bd_news.spiders.base import BasePoliticsSpider


class BanglaTribuneSpider(BasePoliticsSpider):
    name = "bangla_tribune"
    source_key = "bangla_tribune"
    source_label = "Bangla Tribune"
    language_default = "bn"
    allowed_domains = ["banglatribune.com"]
    url_must_contain = ["/politics/"]
    url_must_not_contain = ["/video/", "/photo/"]

    async def start(self):
        yield scrapy.Request(
            "https://www.banglatribune.com/news-sitemap.xml",
            callback=self.parse_sitemap,
        )
