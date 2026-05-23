import scrapy


class ArticleItem(scrapy.Item):
    url = scrapy.Field()
    source = scrapy.Field()
    title = scrapy.Field()
    content = scrapy.Field()
    language = scrapy.Field()
    published_at = scrapy.Field()
    _content_hash = scrapy.Field()
    _article_id = scrapy.Field()
