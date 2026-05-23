from bd_news.spiders.base import BasePoliticsSpider


class AmarDeshSpider(BasePoliticsSpider):
    name = "amar_desh"
    source_key = "amar_desh"
    source_label = "Amar Desh"
    language_default = "bn"
    allowed_domains = ["dailyamardesh.com"]
    start_urls = [
        "https://www.dailyamardesh.com/politics",
        "https://www.dailyamardesh.com/politics/bnp",
        "https://www.dailyamardesh.com/politics/awami-league",
        "https://www.dailyamardesh.com/politics/jamaat",
        "https://www.dailyamardesh.com/politics/islami-andolan",
    ]
    article_link_selectors = [
        "a[href^='/politics/']::attr(href)",
    ]
    url_must_contain = ["/politics/"]
    url_must_not_contain = ["/video/", "/photo/"]
