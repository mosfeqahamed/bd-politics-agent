from collections import defaultdict

from agent.state import AgentState


def source_grouper_node(state: AgentState) -> AgentState:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for c in state.get("retrieved_chunks", []):
        meta = c.get("metadata", {}) or {}
        src = meta.get("source", "Unknown")
        grouped[src].append(
            {
                "text": c.get("text", ""),
                "url": meta.get("url", ""),
                "title": meta.get("title", ""),
                "published_at": meta.get("published_at", ""),
                "language": meta.get("language", ""),
            }
        )
    return {**state, "grouped_chunks": dict(grouped)}
