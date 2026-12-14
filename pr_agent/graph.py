"""graph.py - Connects the nodes into the two LangGraph workflows."""

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from . import routing
from .nodes_review import make_review_nodes
from .nodes_triage import make_triage_nodes
from .state import ReviewState, TriageState


def build_review_graph(deps, checkpointer=None):
    n = make_review_nodes(deps)
    g = StateGraph(ReviewState)

    g.add_node("fetch_pr", n.fetch_pr)
    g.add_node("guard", n.guard)
    g.add_node("analyze", n.analyze)
    g.add_node("risk_score", n.risk_score)
    g.add_node("human_review", n.human_review)
    g.add_node("summarize", n.summarize)
    g.add_node("post_comment", n.post_comment)

    g.add_edge(START, "fetch_pr")
    g.add_edge("fetch_pr", "guard")
    g.add_conditional_edges("guard", routing.route_after_guard,
                            {"analyze": "analyze", "end": END})
    g.add_edge("analyze", "risk_score")
    g.add_conditional_edges("risk_score", routing.route_after_risk,
                            {"human_review": "human_review", "summarize": "summarize"})
    g.add_conditional_edges("human_review", routing.route_after_human,
                            {"summarize": "summarize", "end": END})
    g.add_edge("summarize", "post_comment")
    g.add_edge("post_comment", END)

    # The checkpointer is the memory that lets the graph pause and continue.
    return g.compile(checkpointer=checkpointer or MemorySaver())


def build_triage_graph(deps, checkpointer=None):
    n = make_triage_nodes(deps)
    g = StateGraph(TriageState)

    g.add_node("fetch_issue", n.fetch_issue)
    g.add_node("guard", n.guard)
    g.add_node("classify_issue", n.classify_issue)
    g.add_node("find_duplicate", n.find_duplicate)
    g.add_node("human_review", n.human_review)
    g.add_node("post_triage", n.post_triage)

    g.add_edge(START, "fetch_issue")
    g.add_edge("fetch_issue", "guard")
    g.add_conditional_edges("guard", routing.route_after_triage_guard,
                            {"classify_issue": "classify_issue", "end": END})
    g.add_edge("classify_issue", "find_duplicate")
    g.add_conditional_edges("find_duplicate", routing.route_after_duplicate,
                            {"human_review": "human_review", "post_triage": "post_triage"})
    g.add_conditional_edges("human_review", routing.route_after_triage_human,
                            {"post_triage": "post_triage", "end": END})
    g.add_edge("post_triage", END)

    return g.compile(checkpointer=checkpointer or MemorySaver())