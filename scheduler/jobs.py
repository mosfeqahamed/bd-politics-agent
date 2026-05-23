import logging
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from config import (
    ARTICLE_RETENTION_DAYS,
    SCRAPE_HOUR,
    SCRAPE_MINUTE,
    ROOT_DIR,
)
from storage import db, vector_store


logger = logging.getLogger(__name__)

_scheduler: Optional[BackgroundScheduler] = None

SCRAPER_DIR = ROOT_DIR / "scraper"

SPIDERS = [
    "prothom_alo",
    "daily_star",
    "bdnews24",
    "bangla_tribune",
    "jugantor",
    "amar_desh",
]


_STATS_KEYS = (
    "item_scraped_count",
    "item_dropped_count",
    "downloader/response_status_count/200",
    "downloader/response_status_count/404",
    "downloader/response_status_count/403",
    "robotstxt/forbidden",
    "log_count/ERROR",
    "elapsed_time_seconds",
    "finish_reason",
)


def _extract_stats(stderr: str) -> dict:
    out: dict[str, str] = {}
    for line in stderr.splitlines():
        for key in _STATS_KEYS:
            if f"'{key}'" in line:
                value = line.split(":", 1)[-1].strip().rstrip(",").strip()
                out[key] = value
    return out


def run_all_spiders() -> dict:
    results: dict[str, dict] = {}
    for name in SPIDERS:
        logger.info("Starting spider %s", name)
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "scrapy", "crawl", name],
                cwd=str(SCRAPER_DIR),
                capture_output=True,
                text=True,
                timeout=60 * 30,
            )
            stats = _extract_stats(proc.stderr or "")
            entry = {"rc": proc.returncode, "stats": stats}
            results[name] = entry
            if proc.returncode == 0:
                logger.info("Spider %s finished: %s", name, stats)
            else:
                logger.warning(
                    "Spider %s failed rc=%d stats=%s tail=%s",
                    name,
                    proc.returncode,
                    stats,
                    (proc.stderr or "")[-800:],
                )
        except subprocess.TimeoutExpired:
            results[name] = {"rc": -1, "error": "timeout"}
            logger.warning("Spider %s timed out", name)
        except Exception as e:
            results[name] = {"rc": -1, "error": str(e)}
            logger.warning("Spider %s raised: %s", name, e)
    return results


def run_one_spider(name: str) -> dict:
    logger.info("Starting spider %s (one-off)", name)
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "scrapy", "crawl", name],
            cwd=str(SCRAPER_DIR),
            capture_output=True,
            text=True,
            timeout=60 * 30,
        )
        stats = _extract_stats(proc.stderr or "")
        logger.info("Spider %s finished rc=%d stats=%s", name, proc.returncode, stats)
        return {"rc": proc.returncode, "stats": stats, "stderr_tail": (proc.stderr or "")[-1500:]}
    except subprocess.TimeoutExpired:
        return {"rc": -1, "error": "timeout"}
    except Exception as e:
        return {"rc": -1, "error": str(e)}


def cleanup_old_articles() -> int:
    import json

    rows = db.articles_older_than(ARTICLE_RETENTION_DAYS)
    if not rows:
        return 0
    chroma_ids: list[str] = []
    article_ids: list[int] = []
    for row in rows:
        article_ids.append(row["id"])
        try:
            ids = json.loads(row.get("chroma_ids") or "[]")
            if isinstance(ids, list):
                chroma_ids.extend(ids)
        except (ValueError, TypeError):
            continue
    if chroma_ids:
        try:
            vector_store.delete_by_ids(chroma_ids)
        except Exception as e:
            logger.warning("Failed to delete some Chroma chunks: %s", e)
    deleted = db.delete_articles(article_ids)
    logger.info(
        "Cleanup removed %d articles and %d chroma chunks", deleted, len(chroma_ids)
    )
    return deleted


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    sched = BackgroundScheduler(daemon=True, timezone="Asia/Dhaka")
    sched.add_job(
        func=run_all_spiders,
        trigger=CronTrigger(hour=SCRAPE_HOUR, minute=SCRAPE_MINUTE),
        id="daily_scrape",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    sched.add_job(
        func=cleanup_old_articles,
        trigger=CronTrigger(day_of_week="sun", hour=3, minute=0),
        id="weekly_cleanup",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    sched.start()
    _scheduler = sched
    logger.info("Scheduler started with daily_scrape and weekly_cleanup jobs")
    return _scheduler


def next_run_time(job_id: str) -> Optional[datetime]:
    sched = _scheduler
    if not sched:
        return None
    job = sched.get_job(job_id)
    return job.next_run_time if job else None
