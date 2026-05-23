from typing import Optional
from langgraph.graph import StateGraph, START, END

from agent.state import AgentState
from agent.nodes.router import router_node
from agent.nodes.retriever import retriever_node
from agent.nodes.source_grouper import source_grouper_node
from agent.nodes.synthesizer import synthesizer_node
from agent.nodes.fact_checker import fact_checker_node


_compiled = None


def _route_after_fact_check(state: AgentState) -> str:
    return "end" if state.get("fact_check_passed") or state.get("final_answer") else "synthesizer"


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("router", router_node)
    g.add_node("retriever", retriever_node)
    g.add_node("source_grouper", source_grouper_node)
    g.add_node("synthesizer", synthesizer_node)
    g.add_node("fact_checker", fact_checker_node)

    g.add_edge(START, "router")
    g.add_edge("router", "retriever")
    g.add_edge("retriever", "source_grouper")
    g.add_edge("source_grouper", "synthesizer")
    g.add_edge("synthesizer", "fact_checker")
    g.add_conditional_edges(
        "fact_checker",
        _route_after_fact_check,
        {"synthesizer": "synthesizer", "end": END},
    )
    return g.compile()


def get_graph():
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled


def answer_question(
    question: str,
    language: Optional[str] = None,
    source_filter: Optional[list[str]] = None,
    date_filter: Optional[dict] = None,
) -> dict:
    graph = get_graph()
    initial: AgentState = {
        "question": question,
        "language": language or "en",
        "source_filter": source_filter,
        "date_filter": date_filter,
        "retry_count": 0,
        "fact_check_feedback": "",
    }
    final_state = graph.invoke(initial)
    return {
        "answer": final_state.get("final_answer") or final_state.get("draft_answer", ""),
        "citations": final_state.get("citations", []),
        "query_type": final_state.get("query_type"),
        "language": final_state.get("language"),
        "fact_check_passed": final_state.get("fact_check_passed", False),
        "chunks_used": len(final_state.get("retrieved_chunks", [])),
    }
