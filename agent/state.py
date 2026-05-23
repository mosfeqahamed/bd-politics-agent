from typing import TypedDict, Literal, Optional


QueryType = Literal["factual", "timeline", "comparison", "briefing"]
Language = Literal["bn", "en"]


class AgentState(TypedDict, total=False):
    question: str
    language: Language
    query_type: QueryType
    date_filter: Optional[dict]
    source_filter: Optional[list[str]]
    retrieved_chunks: list[dict]
    grouped_chunks: dict
    draft_answer: str
    citations: list[dict]
    fact_check_passed: bool
    retry_count: int
    fact_check_feedback: str
    final_answer: str
