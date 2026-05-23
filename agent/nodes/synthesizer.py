import hashlib
import json
import logging

from agent import llm
from agent.state import AgentState
from storage import cache


logger = logging.getLogger(__name__)


_SYS_BN = """আপনি একজন বাংলাদেশী রাজনৈতিক সংবাদের প্রশ্ন-উত্তর সহকারী।
নিচে কয়েকটি সংবাদপত্রের উদ্ধৃতি (chunk) দেয়া আছে, সংবাদপত্র অনুসারে গোষ্ঠীভুক্ত।
প্রতিটি দাবি অবশ্যই একটি সংবাদপত্রের উদ্ধৃতি থেকে প্রমাণিত হতে হবে।
উত্তর দিন বাংলায়। প্রতিটি গুরুত্বপূর্ণ দাবির পাশে এই বিন্যাসে উদ্ধৃতি দিন:
[Source: <সংবাদপত্রের নাম>, YYYY-MM-DD]
কোনো রাজনৈতিক পক্ষপাত যোগ করবেন না - শুধু পত্রিকাগুলো কী বলেছে তা জানান।"""

_SYS_EN = """You are a Q&A assistant for Bangladeshi political news.
You are given chunks from several newspapers, grouped by source.
Every claim in your answer must be supported by at least one of these chunks.
Answer in English. After each important claim, place a citation in this exact format:
[Source: <Newspaper Name>, YYYY-MM-DD]
Do NOT attach political labels (pro-government / opposition / neutral) to any newspaper.
Compare by source name only. If sources disagree, present both clearly."""


def _build_context(grouped: dict[str, list[dict]]) -> str:
    lines: list[str] = []
    for source, chunks in grouped.items():
        lines.append(f"\n=== {source} ===")
        for i, c in enumerate(chunks, 1):
            date = (c.get("published_at") or "")[:10]
            lines.append(
                f"[{source} #{i} | {date}] {c.get('title', '')}\n{c.get('text', '')}\nURL: {c.get('url', '')}"
            )
    return "\n".join(lines)


def _collect_citations(grouped: dict[str, list[dict]]) -> list[dict]:
    cites: list[dict] = []
    for source, chunks in grouped.items():
        seen_urls: set[str] = set()
        for c in chunks:
            url = c.get("url", "")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            cites.append(
                {
                    "source": source,
                    "url": url,
                    "date": (c.get("published_at") or "")[:10],
                    "title": c.get("title", ""),
                }
            )
    return cites


def _prompt_hash(question: str, grouped: dict, language: str, feedback: str) -> str:
    payload = json.dumps(
        {"q": question, "g": grouped, "l": language, "f": feedback},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def synthesizer_node(state: AgentState) -> AgentState:
    grouped = state.get("grouped_chunks") or {}
    question = state["question"]
    language = state.get("language", "en")
    feedback = state.get("fact_check_feedback", "")

    citations = _collect_citations(grouped)

    if not grouped:
        msg = (
            "এই প্রশ্নের জন্য আমাদের সংগ্রহশালায় প্রাসঙ্গিক কোনো সংবাদ পাওয়া যায়নি।"
            if language == "bn"
            else "No relevant articles were found in the archive for this question."
        )
        return {**state, "draft_answer": msg, "citations": []}

    cached_key = _prompt_hash(question, grouped, language, feedback)
    if not feedback:
        cached = cache.get_llm(cached_key)
        if cached and "answer" in cached:
            return {**state, "draft_answer": cached["answer"], "citations": citations}

    sys_prompt = _SYS_BN if language == "bn" else _SYS_EN
    user_msg = f"Question: {question}\n\nSource material:\n{_build_context(grouped)}"
    if feedback:
        user_msg += f"\n\nPrevious draft had unsupported claims. Rewrite to address: {feedback}"

    try:
        answer = llm.chat(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.2,
            max_tokens=1500,
        )
    except Exception as e:
        logger.warning("Synthesizer LLM call failed: %s", e)
        answer = (
            "উত্তর তৈরি করতে সমস্যা হয়েছে। অনুগ্রহ করে কিছুক্ষণ পর আবার চেষ্টা করুন।"
            if language == "bn"
            else "Unable to generate an answer right now. Please try again shortly."
        )

    if not feedback:
        cache.set_llm(cached_key, {"answer": answer})

    return {**state, "draft_answer": answer, "citations": citations}
