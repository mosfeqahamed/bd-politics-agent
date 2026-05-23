import logging
import threading
from datetime import datetime, timedelta

import streamlit as st

from logging_setup import setup_logging
from config import SOURCES

setup_logging()
from storage import db, cache, embedder, vector_store
from agent import llm
from agent.graph import build_graph
from agent.nodes.router import router_node
from agent.nodes.retriever import retriever_node
from agent.nodes.source_grouper import source_grouper_node
from agent.nodes.synthesizer import _build_context, _collect_citations, _SYS_BN, _SYS_EN
from scheduler import jobs as scheduler_jobs


@st.cache_resource
def get_embedder():
    return embedder.get_model()


@st.cache_resource
def get_chroma():
    return vector_store.get_collection()


@st.cache_resource
def get_redis():
    return cache.get_client()


@st.cache_resource
def get_graph_compiled():
    return build_graph()


@st.cache_resource
def get_scheduler_singleton():
    db.init_db()
    return scheduler_jobs.get_scheduler()


def _run_state_through_pre_synth(state: dict) -> dict:
    state = router_node(state)
    state = retriever_node(state)
    state = source_grouper_node(state)
    return state


def _stream_answer(state: dict):
    grouped = state.get("grouped_chunks") or {}
    language = state.get("language", "en")
    citations = _collect_citations(grouped)

    if not grouped:
        empty_msg = (
            "এই প্রশ্নের জন্য আমাদের সংগ্রহশালায় প্রাসঙ্গিক কোনো সংবাদ পাওয়া যায়নি।"
            if language == "bn"
            else "No relevant articles were found in the archive for this question."
        )
        yield empty_msg
        st.session_state["_last_citations"] = []
        return

    sys_prompt = _SYS_BN if language == "bn" else _SYS_EN
    user_msg = f"Question: {state['question']}\n\nSource material:\n{_build_context(grouped)}"

    try:
        full = ""
        for piece in llm.stream_chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.2,
            max_tokens=1500,
        ):
            full += piece
            yield piece
        st.session_state["_last_draft"] = full
    except Exception as e:
        err = f"\n\n_LLM error: {e}_"
        yield err
    st.session_state["_last_citations"] = citations


def _render_citations(citations: list[dict]) -> None:
    if not citations:
        return
    st.markdown("**Sources:**")
    for c in citations:
        title = c.get("title") or c.get("url")
        date = c.get("date") or ""
        st.markdown(f"- [{c['source']} — {title}]({c['url']})  ·  {date}")


def render_sidebar() -> dict:
    st.sidebar.header("Filters")
    source_labels = list(SOURCES.values())
    selected_sources = st.sidebar.multiselect(
        "Sources",
        source_labels,
        default=source_labels,
    )

    today = datetime.utcnow().date()
    default_start = today - timedelta(days=30)
    start_date = st.sidebar.date_input("From", value=default_start)
    end_date = st.sidebar.date_input("To", value=today)

    lang_choice = st.sidebar.radio(
        "Answer language",
        options=["English", "Bangla", "Auto"],
        index=2,
        horizontal=True,
    )

    briefing_clicked = st.sidebar.button("Today's Briefing", use_container_width=True)

    return {
        "sources": selected_sources or source_labels,
        "date_filter": {
            "start": datetime.combine(start_date, datetime.min.time()).isoformat(),
            "end": datetime.combine(end_date, datetime.max.time()).isoformat(),
        },
        "language": {"English": "en", "Bangla": "bn", "Auto": None}[lang_choice],
        "briefing_clicked": briefing_clicked,
    }


def render_admin_panel():
    with st.expander("Admin"):
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Run scrape now (foreground)"):
                with st.spinner("Running all 6 spiders... this can take a few minutes"):
                    results = scheduler_jobs.run_all_spiders()
                st.success("Scrape finished. Per-spider stats:")
                st.json(results)
            if st.button("Run one spider: prothom_alo"):
                with st.spinner("Running prothom_alo..."):
                    results = scheduler_jobs.run_one_spider("prothom_alo")
                st.json(results)
            if st.button("Run cleanup now"):
                n = scheduler_jobs.cleanup_old_articles()
                st.success(f"Removed {n} articles older than retention window.")

        with col2:
            st.write("**Article counts**")
            counts = db.count_by_source()
            if counts:
                st.json(counts)
            else:
                st.caption("No articles yet.")

        last = db.last_scraped_at()
        st.caption(f"Last article scraped at: {last.isoformat() if last else 'never'}")
        next_scrape = scheduler_jobs.next_run_time("daily_scrape")
        next_clean = scheduler_jobs.next_run_time("weekly_cleanup")
        st.caption(f"Next scheduled scrape: {next_scrape}")
        st.caption(f"Next scheduled cleanup: {next_clean}")

        st.write("**Redis cache stats**")
        st.json(cache.stats())

        st.write("**Chroma chunks**")
        try:
            st.write(vector_store.collection_count())
        except Exception as e:
            st.caption(f"Chroma error: {e}")


def _generate_briefing(filters: dict) -> tuple[str, list[dict]]:
    today_iso = datetime.utcnow().date().isoformat()
    cached = cache.get_briefing(today_iso)
    if cached:
        return cached, []

    state = _run_state_through_pre_synth(
        {
            "question": "Summarize the most important Bangladeshi political news from today across all major newspapers.",
            "language": filters["language"] or "en",
            "source_filter": filters["sources"],
            "date_filter": {
                "start": datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
                "end": datetime.utcnow().isoformat(),
            },
            "retry_count": 0,
            "fact_check_feedback": "",
        }
    )
    grouped = state.get("grouped_chunks") or {}
    if not grouped:
        return ("No articles found for today yet. Try running a scrape from the admin panel.", [])

    sys_prompt = _SYS_BN if filters["language"] == "bn" else _SYS_EN
    user_msg = (
        "Write a 5-7 sentence briefing of today's Bangladeshi politics, "
        "covering the main stories. Cite each claim with [Source: Newspaper, YYYY-MM-DD].\n\n"
        f"Source material:\n{_build_context(grouped)}"
    )
    try:
        text = llm.chat(
            [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}],
            temperature=0.3,
            max_tokens=800,
        )
    except Exception as e:
        return (f"Could not generate briefing: {e}", _collect_citations(grouped))
    cache.set_briefing(today_iso, text)
    return text, _collect_citations(grouped)


def main():
    st.set_page_config(page_title="Bangladesh Politics Agent", layout="wide")
    st.title("Bangladesh Politics Agent")
    st.caption("Multi-source political news Q&A. Citations link back to the original articles.")

    get_embedder()
    get_chroma()
    get_redis()
    get_graph_compiled()
    get_scheduler_singleton()

    filters = render_sidebar()
    render_admin_panel()

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    if filters["briefing_clicked"]:
        with st.spinner("Generating today's briefing..."):
            text, cites = _generate_briefing(filters)
        st.session_state["messages"].append(
            {"role": "assistant", "content": text, "citations": cites}
        )

    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("citations"):
                _render_citations(msg["citations"])

    prompt = st.chat_input("Ask about Bangladeshi politics (Bangla or English)...")
    if prompt:
        st.session_state["messages"].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            state = _run_state_through_pre_synth(
                {
                    "question": prompt,
                    "language": filters["language"] or "",
                    "source_filter": filters["sources"],
                    "date_filter": filters["date_filter"],
                    "retry_count": 0,
                    "fact_check_feedback": "",
                }
            )
            placeholder = st.empty()
            buf = ""
            for piece in _stream_answer(state):
                buf += piece
                placeholder.markdown(buf)
            cites = st.session_state.get("_last_citations", [])
            _render_citations(cites)

        st.session_state["messages"].append(
            {"role": "assistant", "content": buf, "citations": cites}
        )


if __name__ == "__main__":
    main()
