import logging
from datetime import datetime, timedelta

from agent import llm
from agent.state import AgentState


logger = logging.getLogger(__name__)


_ROUTER_PROMPT = """You are a query classifier for a Bangladeshi political news Q&A system.
Classify the user's question into exactly one of these categories:
- factual: a single fact lookup (who/what/when/where for a single event)
- timeline: chronological events about a person, party, or topic over time
- comparison: how different newspapers reported the same event
- briefing: a request for today's summary or daily roundup

Also detect language ("bn" for Bangla, "en" for English) and extract any
date range hints (e.g., "last week", "in March 2025", "today") and source hints
(e.g., "Prothom Alo says...").

Respond with strict JSON:
{
  "query_type": "factual|timeline|comparison|briefing",
  "language": "bn|en",
  "date_hint": "today|yesterday|last_7d|last_30d|none",
  "source_hint": ["source name", ...]
}
"""


def _date_filter_from_hint(hint: str) -> dict | None:
    now = datetime.utcnow()
    if hint == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return {"start": start.isoformat(), "end": now.isoformat()}
    if hint == "yesterday":
        end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=1)
        return {"start": start.isoformat(), "end": end.isoformat()}
    if hint == "last_7d":
        return {"start": (now - timedelta(days=7)).isoformat(), "end": now.isoformat()}
    if hint == "last_30d":
        return {"start": (now - timedelta(days=30)).isoformat(), "end": now.isoformat()}
    return None


def router_node(state: AgentState) -> AgentState:
    question = state["question"]
    messages = [
        {"role": "system", "content": _ROUTER_PROMPT},
        {"role": "user", "content": question},
    ]
    try:
        parsed = llm.chat_json(messages, temperature=0.0)
    except Exception as e:
        logger.warning("Router LLM call failed, falling back to defaults: %s", e)
        parsed = {}

    qt = parsed.get("query_type", "factual")
    if qt not in ("factual", "timeline", "comparison", "briefing"):
        qt = "factual"

    lang = state.get("language") or parsed.get("language") or "en"
    if lang not in ("bn", "en"):
        lang = "en"

    df = state.get("date_filter") or _date_filter_from_hint(parsed.get("date_hint", "none"))
    sf = state.get("source_filter") or parsed.get("source_hint") or None
    if isinstance(sf, list) and not sf:
        sf = None

    return {
        **state,
        "query_type": qt,
        "language": lang,
        "date_filter": df,
        "source_filter": sf,
        "retry_count": 0,
    }
