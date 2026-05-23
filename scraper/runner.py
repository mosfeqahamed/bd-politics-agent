import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

SCRAPER_DIR = Path(__file__).resolve().parent
if str(SCRAPER_DIR) not in sys.path:
    sys.path.insert(0, str(SCRAPER_DIR))


SPIDERS = [
    "prothom_alo",
    "daily_star",
    "bdnews24",
    "bangla_tribune",
    "jugantor",
    "amar_desh",
]


def run_all_spiders() -> None:
    from scrapy.crawler import CrawlerProcess
    from scrapy.utils.project import get_project_settings
    import os

    os.chdir(SCRAPER_DIR)
    settings = get_project_settings()
    process = CrawlerProcess(settings=settings)
    for name in SPIDERS:
        try:
            process.crawl(name)
        except Exception as e:
            logger.warning("Failed to schedule spider %s: %s", name, e)
    process.start()


def run_one(name: str) -> None:
    from scrapy.crawler import CrawlerProcess
    from scrapy.utils.project import get_project_settings
    import os

    os.chdir(SCRAPER_DIR)
    settings = get_project_settings()
    process = CrawlerProcess(settings=settings)
    process.crawl(name)
    process.start()
