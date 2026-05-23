from bd_news.spiders.base import BasePoliticsSpider


class DailyStarSpider(BasePoliticsSpider):
    name = "daily_star"
    source_key = "daily_star"
    source_label = "The Daily Star"
    language_default = "en"
    allowed_domains = ["thedailystar.net"]
    start_urls = [
        "https://www.thedailystar.net/politics",
        "https://www.thedailystar.net/news/politics",
    ]
    article_link_selectors = [
        "a[href*='/politics/news/']::attr(href)",
        "a[href*='/news/bangladesh/politics/']::attr(href)",
    ]
    url_must_contain = ["/politics/news/"]
    url_must_not_contain = ["/video/", "/photo/", "/multimedia/", "/gallery/"]
