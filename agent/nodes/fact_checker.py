import logging

from agent import llm
from agent.state import AgentState
from config import FACT_CHECK_MAX_RETRIES


logger = logging.getLogger(__name__)


_FACT_CHECK_PROMPT = """You are a strict fact-checker for a news Q&A system.
You receive a DRAFT ANSWER and a set of SOURCE CHUNKS grouped by newspaper.
For every factual claim in the draft, decide if at least one source chunk supports it.

Reply with strict JSON:
{
  "passed": true|false,
  "unsupported_claims": ["claim text", ...],
  "feedback": "short instruction telling the writer how to fix the draft"
}

If everything is supported, set passed=true and unsupported_claims=[]."""


def _build_context(grouped: dict[str, list[dict]]) -> str:
    parts: list[str] = []
    for source, chunks in grouped.items():
        for i, c in enumerate(chunks, 1):
            date = (c.get("published_at") or "")[:10]
            parts.append(f"[{source} #{i} | {date}] {c.get('text', '')}")
    return "\n\n".join(parts)


def fact_checker_node(state: AgentState) -> AgentState:
    draft = state.get("draft_answer", "")
    grouped = state.get("grouped_chunks", {}) or {}

    if not draft or not grouped:
        return {**state, "fact_check_passed": True, "final_answer": draft}

    user = f"DRAFT ANSWER:\n{draft}\n\nSOURCE CHUNKS:\n{_build_context(grouped)}"
    try:
        parsed = llm.chat_json(
            [
                {"role": "system", "content": _FACT_CHECK_PROMPT},
                {"role": "user", "content": user},
            ],
            temperature=0.0,
        )
    except Exception as e:
        logger.warning("Fact-checker failed, accepting draft as-is: %s", e)
        return {**state, "fact_check_passed": True, "final_answer": draft}

    passed = bool(parsed.get("passed", False))
    retry_count = int(state.get("retry_count", 0))

    if passed:
        return {**state, "fact_check_passed": True, "final_answer": draft}

    if retry_count >= FACT_CHECK_MAX_RETRIES:
        disclaimer = (
            "\n\n_দ্রষ্টব্য: কিছু দাবি সম্পূর্ণভাবে যাচাই করা যায়নি; উপরের উদ্ধৃতিগুলো দেখুন।_"
            if state.get("language") == "bn"
            else "\n\n_Note: some claims could not be fully verified; please check the cited sources._"
        )
        return {
            **state,
            "fact_check_passed": False,
            "final_answer": draft + disclaimer,
        }

    return {
        **state,
        "fact_check_passed": False,
        "retry_count": retry_count + 1,
        "fact_check_feedback": str(parsed.get("feedback", ""))
        + " Unsupported: "
        + "; ".join(parsed.get("unsupported_claims", [])),
    }
