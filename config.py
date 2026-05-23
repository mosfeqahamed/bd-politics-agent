import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = DATA_DIR / "logs"
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


def _abs_path(value: str) -> str:
    p = Path(value)
    if not p.is_absolute():
        p = ROOT_DIR / p
    return str(p.resolve())


CHROMA_PATH = _abs_path(os.getenv("CHROMA_PATH", str(DATA_DIR / "chroma")))
SQLITE_PATH = _abs_path(os.getenv("SQLITE_PATH", str(DATA_DIR / "articles.db")))

ARTICLE_RETENTION_DAYS = int(os.getenv("ARTICLE_RETENTION_DAYS", "365"))
SCRAPE_HOUR = int(os.getenv("SCRAPE_HOUR", "6"))
SCRAPE_MINUTE = int(os.getenv("SCRAPE_MINUTE", "0"))

EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIM = 1024

CHROMA_COLLECTION = "bd_politics"

CHUNK_SIZE_TOKENS = 500
CHUNK_OVERLAP_TOKENS = 50

RETRIEVAL_TOP_K = 10
RETRIEVAL_MAX_PER_SOURCE = 3

LLM_CACHE_TTL_SECONDS = 24 * 60 * 60
BRIEFING_CACHE_TTL_SECONDS = 24 * 60 * 60

FACT_CHECK_MAX_RETRIES = 2

SOURCES = {
    "prothom_alo": "Prothom Alo",
    "daily_star": "The Daily Star",
    "bdnews24": "BDNews24",
    "bangla_tribune": "Bangla Tribune",
    "jugantor": "Jugantor",
    "amar_desh": "Amar Desh",
}
