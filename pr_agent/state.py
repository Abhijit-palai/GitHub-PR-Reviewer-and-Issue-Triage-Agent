"""state.py - The shared notebook of each graph.

NOTE: LangGraph does not allow a node name to equal a state key.
That is why the risk number is called `risk_points`, not `risk_score`.
"""

from typing import Any, Dict, List, TypedDict


class ReviewState(TypedDict, total=False):
    # input
    pr_url: str
    # fetched from GitHub
    owner: str
    repo: str
    pr_number: int
    pr_title: str
    pr_description: str
    diff: str
    files: List[Dict[str, Any]]
    # guard
    blocked: bool
    guard_verdict: str
    guard_reason: str
    # analyze
    pr_goal: str
    findings: List[Dict[str, Any]]
    diff_truncated: bool
    # risk
    risk_level: str
    risk_points: int
    risk_reasons: List[str]
    # human
    human_decision: str
    human_note: str
    # output
    summary: str
    posted: bool
    post_result: str


class TriageState(TypedDict, total=False):
    issue_url: str
    owner: str
    repo: str
    issue_number: int
    issue_title: str
    issue_body: str
    blocked: bool
    guard_verdict: str
    guard_reason: str
    label: str
    priority: str
    reason: str
    needs_human: bool
    duplicate_of: int
    duplicate_reason: str
    human_decision: str
    human_note: str
    comment: str
    posted: bool
    post_result: str
