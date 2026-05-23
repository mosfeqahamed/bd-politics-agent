# Bangladesh Political News Agent

An AI-powered Q&A agent that **scrapes Bangladeshi political news from six major
newspapers every day, keeps a rolling one-year archive, and answers questions in
Bangla or English with citations that link back to the original articles.**

Ask it things like:

- "What is happening with BNP recently?"
- "জামায়াতের সর্বশেষ অবস্থান কী?"
- "How did different newspapers cover the latest political rally?"

…and it returns an answer composed from real articles it actually scraped, with
each factual claim tagged to the newspaper that reported it.

![Screenshot of the Streamlit chat UI with sources sidebar, an answer in English, and clickable citations](image/image1.png)

---

## What this project is

It's a self-contained pipeline with three independent layers:

1. **Ingestion** — Six Scrapy spiders pull articles from the politics section of
   each newspaper every day. Each article is cleaned, de-duplicated, chunked
   (~500 tokens, sentence-aware), embedded with the multilingual BAAI/bge-m3
   model, and stored in Chroma (vectors) and SQLite (metadata).
2. **Agent** — A LangGraph state machine with five nodes
   (router → retriever → source grouper → synthesizer → fact-checker) uses the
   DeepSeek LLM to generate an answer grounded in retrieved chunks. The
   fact-checker can loop the synthesizer back up to two times if any claim is
   not supported by a retrieved chunk.
3. **Presentation** — One Streamlit app for chat, source/date filters,
   "Today's Briefing", and an admin panel (manual scrape, article counts, cache
   stats, schedule status).

Everything runs on a single machine. No Docker, no cloud, no API service — just
`uv run streamlit run app.py`.

## Tech stack

| Component | Choice |
|---|---|
| Language | Python 3.11+ |
| Package manager | **uv** (pyproject.toml + uv.lock) |
| Scraping | Scrapy 2.16, six site-specific spiders |
| Vector store | Chroma (local, file-based, persistent) |
| Metadata store | SQLite |
| Embeddings | BAAI/bge-m3 (multilingual, runs locally via sentence-transformers) |
| LLM | DeepSeek API (`deepseek-chat`) |
| Agent framework | LangGraph + LangChain |
| Caching | Redis (3 layers: LLM responses 24h, query embeddings ∞, daily briefing 24h) |
| Scheduler | APScheduler (in-process, runs inside Streamlit) |
| Frontend | Streamlit |

## Sources

| # | Newspaper | Languages | Discovery method |
|---|---|---|---|
| 1 | **Prothom Alo** | Bangla / English | Quintype JSON API (`/api/v1/collections/politics`) |
| 2 | **The Daily Star** | English | Static politics index HTML |
| 3 | **BDNews24** | Bangla / English | _Blocked by Cloudflare; spider exits cleanly with a logged warning_ |
| 4 | **Bangla Tribune** | Bangla | `news-sitemap.xml` |
| 5 | **Jugantor** | Bangla | `news_sitemap.xml` |
| 6 | **Amar Desh** | Bangla | Static politics index HTML |

Only the **politics section** of each site is scraped. Both Bangla and English
articles are stored in the same vector space — bge-m3 handles both natively.

## Architecture

```
            Daily 06:00 (Asia/Dhaka)                         User asks a question
                    │                                                │
                    ▼                                                ▼
          ┌──────────────────┐                          ┌──────────────────────┐
          │   APScheduler    │                          │     Streamlit UI     │
          └────────┬─────────┘                          └──────────┬───────────┘
                   │                                               │
                   ▼                                               ▼
          ┌──────────────────┐                          ┌──────────────────────┐
          │ Scrapy: 6 spiders│                          │     LangGraph        │
          │ (politics only)  │                          │  ┌────────────────┐  │
          └────────┬─────────┘                          │  │     Router     │  │
                   │                                    │  └────────┬───────┘  │
                   ▼ ArticleItem                        │           ▼          │
          ┌──────────────────┐                          │  ┌────────────────┐  │
          │  Pipelines:      │                          │  │   Retriever    │◄─┼── Chroma + Redis
          │  clean → dedupe  │                          │  └────────┬───────┘  │
          │  → DB → chunk    │                          │           ▼          │
          │  → embed         │                          │  ┌────────────────┐  │
          └────────┬─────────┘                          │  │ Source Grouper │  │
                   │                                    │  └────────┬───────┘  │
                   ▼                                    │           ▼          │
       ┌──────────────────────┐                         │  ┌────────────────┐  │
       │   SQLite (metadata)  │◄────────────────────────┼─►│  Synthesizer   │◄─┼── DeepSeek
       │   Chroma (vectors)   │                         │  └────────┬───────┘  │
       └──────────────────────┘                         │           ▼          │
                                                        │  ┌────────────────┐  │
                                                        │  │  Fact-Checker  │  │
                                                        │  └────────┬───────┘  │
                                                        │     loop (max 2)     │
                                                        └──────────┬───────────┘
                                                                   ▼
                                                              Answer + citations
```

## How the agent answers a question

1. **Router** — DeepSeek classifies the question into `factual`, `timeline`,
   `comparison`, or `briefing`, and detects language + any date/source hints.
2. **Retriever** — Embeds the question with bge-m3 (Redis-cached), queries
   Chroma top-20, then re-ranks for source diversity (max 3 chunks per source)
   and keeps the top 10. Result is also Redis-cached for one hour.
3. **Source Grouper** — Buckets chunks by newspaper into
   `{Prothom Alo: [...], Daily Star: [...], ...}` so the synthesizer can compare
   what each paper said.
4. **Synthesizer** — Asks DeepSeek to draft an answer with inline citations in
   the format `[Source: Newspaper Name, YYYY-MM-DD]`. The full answer is
   Redis-cached for 24 h.
5. **Fact-Checker** — A second DeepSeek call verifies that every factual claim
   maps to at least one retrieved chunk. If not, the draft is sent back to the
   synthesizer with specific feedback (max 2 retries). After two failed retries,
   it returns the best draft with a "could not fully verify" disclaimer.

## Setup

You need: Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), a Redis server (optional but recommended), and a [DeepSeek API key](https://platform.deepseek.com/).

```bash
# 1. Install uv (one-time)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Clone or cd into the project
cd bd-politics-agent

# 3. Pin Python and sync dependencies (creates .venv automatically)
uv python pin 3.11
uv sync

# 4. (Recommended) install and start Redis locally
sudo apt install -y redis-server
sudo systemctl start redis-server

# 5. Create your .env from the template, then add your DeepSeek key
cp .env.example .env
$EDITOR .env

# 6. First run
uv run streamlit run app.py
```

Open the browser tab Streamlit prints (defaults to `http://localhost:8501`).

> The first run downloads the BAAI/bge-m3 embedding model (~2 GB) from
> Hugging Face. This happens once and is cached locally.

## First time using it: populate the archive

The DB starts empty. Either wait for the daily 06:00 scrape, or trigger it
immediately:

- **From the UI**: expand the **Admin** panel and click **"Run scrape now
  (foreground)"**. After a few minutes you'll see per-spider stats showing how
  many articles each one scraped.
- **From the terminal**:
  ```bash
  uv run python -c "from scheduler.jobs import run_all_spiders; print(run_all_spiders())"
  ```

You can also run a single spider:
```bash
cd scraper
uv run --project .. scrapy crawl prothom_alo
```

## Using the app

- **Chat box** at the bottom — ask anything in Bangla or English.
- **Sidebar Filters**:
  - **Sources** — multi-select which newspapers to include.
  - **From / To** — restrict to a date range (default: last 30 days, max
    1 year).
  - **Answer language** — Bangla, English, or Auto (auto-detects from the
    question).
  - **Today's Briefing** — a pre-generated 5–7 sentence summary of today's
    political news. Cached in Redis for 24 h.
- **Admin** expander:
  - Run scrape now (foreground, with per-spider stats)
  - Run one spider (prothom_alo) — useful for debugging
  - Run cleanup now (removes anything older than 1 year)
  - Article counts per source, last scrape time, next scheduled run, Redis
    stats, Chroma chunk count.

## Environment variables

See [.env.example](.env.example):

| Variable | Purpose | Default |
|---|---|---|
| `DEEPSEEK_API_KEY` | Required, your DeepSeek key | — |
| `DEEPSEEK_BASE_URL` | API endpoint | `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Model name | `deepseek-chat` |
| `REDIS_URL` | Cache (degrades gracefully if absent) | `redis://localhost:6379/0` |
| `CHROMA_PATH` | Chroma directory | `./data/chroma` |
| `SQLITE_PATH` | SQLite file | `./data/articles.db` |
| `ARTICLE_RETENTION_DAYS` | Rolling-archive window | `365` |
| `SCRAPE_HOUR` / `SCRAPE_MINUTE` | Daily scrape time (Asia/Dhaka) | `6` / `0` |

Relative paths in `.env` are automatically resolved against the project root,
so all scraping subprocesses and the Streamlit app see the same files.

## Project layout

```
bd-politics-agent/
├── app.py                  Streamlit entry point
├── config.py               All settings (read from .env)
├── logging_setup.py        Rotating-file logger
├── pyproject.toml          uv-managed dependencies
├── uv.lock                 uv lockfile (committed)
├── .python-version         Pinned Python version
├── .env.example            Environment-variable template
├── .streamlit/config.toml  Streamlit settings (file-watcher disabled)
├── image/                  Screenshots used by this README
│
├── scraper/                Scrapy project
│   ├── scrapy.cfg
│   └── bd_news/
│       ├── settings.py     Politeness, throttling, pipelines
│       ├── items.py        ArticleItem schema
│       ├── pipelines.py    clean → dedupe → DB → chunk+embed
│       └── spiders/
│           ├── base.py     Shared parse_article + index/sitemap/Quintype helpers
│           ├── prothom_alo.py
│           ├── daily_star.py
│           ├── bdnews24.py
│           ├── bangla_tribune.py
│           ├── jugantor.py
│           └── amar_desh.py
│
├── storage/
│   ├── db.py               SQLite CRUD
│   ├── vector_store.py     Chroma ops + sentence-aware chunking
│   ├── embedder.py         bge-m3 wrapper
│   └── cache.py            Redis (3 layers) with graceful fallback
│
├── agent/
│   ├── state.py            LangGraph state schema (TypedDict)
│   ├── graph.py            Graph wiring & conditional edges
│   ├── llm.py              DeepSeek client (tenacity retry, streaming)
│   └── nodes/
│       ├── router.py
│       ├── retriever.py
│       ├── source_grouper.py
│       ├── synthesizer.py
│       └── fact_checker.py
│
├── scheduler/
│   └── jobs.py             APScheduler: daily scrape + weekly cleanup
│
└── data/                   Created at runtime
    ├── articles.db         SQLite metadata
    ├── chroma/             Vector DB files
    └── logs/               Rotating logs (data/logs/app.log)
```

## Key design decisions (locked)

- **Multi-source perspective** — comparisons are by source **name** only. No
  political-lean labels (pro-government / opposition / neutral) are attached to
  any newspaper. Users see what each paper reported and judge for themselves.
- **Politics filtering** — only URLs explicitly under each site's politics
  section are scraped. No "scrape broader news then classify with the LLM."
- **Chunking** — ~500 tokens per chunk with 50-token overlap, sentence-boundary
  aware (Bangla full-stop `।` and English `.!?` recognised).
- **Retrieval** — top-10 chunks from Chroma, re-ranked for source diversity
  (max 3 per source) before reaching the synthesizer.
- **Citations** — every factual claim references a source. Format:
  `[Source: Newspaper Name, YYYY-MM-DD]`. Enforced by the fact-checker.
- **Deduplication** — two-level: URL hash (skip if already scraped) and content
  hash (skip if same content under a different URL).
- **Language handling** — detected per article at scrape time, stored in SQLite.
  bge-m3 handles Bangla and English in the same vector space.
- **Fact-check retries** — maximum 2 loops between synthesizer and fact-checker.
  After two failures, the best draft is returned with a disclaimer.
- **Caching** — three Redis layers: LLM responses (24 h), query embeddings
  (no expiry), daily briefing (24 h). All optional; the app runs fine without
  Redis.
- **Scheduling** — APScheduler in-process. Daily scrape at 06:00 Asia/Dhaka,
  weekly cleanup on Sundays at 03:00.
- **Retention** — 1 year. The cleanup job deletes SQLite rows and the
  corresponding Chroma chunks for articles older than 365 days.

## Troubleshooting

- **`No relevant articles were found in the archive for this question.`**
  The DB is empty — run a scrape via the Admin panel or `run_all_spiders()`.
- **BDNews24 always shows 0 articles.**
  Expected. BDNews24 sits behind Cloudflare and blocks our user-agent. To
  re-enable, integrate a JS-rendering middleware such as scrapy-playwright.
- **Streamlit prints a wall of `torchvision` warnings.**
  Already handled — `.streamlit/config.toml` disables the source-file watcher
  that was triggering transformers' lazy image-processor imports.
- **`DEEPSEEK_API_KEY is not configured` in the chat.**
  Edit `.env` and restart Streamlit.
- **Redis unavailable warnings.**
  Harmless. Caching is skipped and everything still works (just slower on
  repeated queries).

## License & scope

Personal research / educational project. Scrapy is configured to respect
`robots.txt` and throttle (2 s delay, AutoThrottle on). Don't redistribute the
scraped article content; the citations always link back to the original
publishers.
