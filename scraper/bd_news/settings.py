import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

BOT_NAME = "bd_news"

SPIDER_MODULES = ["bd_news.spiders"]
NEWSPIDER_MODULE = "bd_news.spiders"

ROBOTSTXT_OBEY = True
DOWNLOAD_DELAY = 2
CONCURRENT_REQUESTS_PER_DOMAIN = 2
USER_AGENT = "bd-politics-agent (personal research project)"

AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_TARGET_CONCURRENCY = 1.0

RETRY_TIMES = 2
HTTPERROR_ALLOWED_CODES = [404]

ITEM_PIPELINES = {
    "bd_news.pipelines.CleanerPipeline": 100,
    "bd_news.pipelines.DeduperPipeline": 200,
    "bd_news.pipelines.DBWriterPipeline": 300,
    "bd_news.pipelines.ChunkEmbedPipeline": 400,
}

REQUEST_FINGERPRINTER_IMPLEMENTATION = "2.7"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
FEED_EXPORT_ENCODING = "utf-8"

LOG_LEVEL = "INFO"
