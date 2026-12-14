"""
Runs every node and decision with a FAKE LLM and the offline demo data.
No API key, no Docker, no internet needed.
"""

import asyncio
from types import SimpleNamespace

from pr_agent import routing
from pr_agent.config import load_settings
from pr_agent.deps import Deps
from pr_agent.github_tools import DemoGateway
from pr_agent.mcp_servers import risk_server
from pr_agent.nodes_review import make_review_nodes
from pr_agent.nodes_triage import make_triage_nodes
from pr_agent.schemas import (AnalyzeResult, DuplicateResult, Finding, GuardResult,
                              IssueClassification)


class FakeStructured:
    def __init__(self, result):
        self.result = result

    async def ainvoke(self, messages):
        return self.result


class FakeLLM:
    def __init__(self, results, text="## Review summary\nFake review."):
        self.results, self.text = results, text

    def with_structured_output(self, schema):
        return FakeStructured(self.results[schema.__name__])

    async def ainvoke(self, messages):
        return SimpleNamespace(content=self.text)


class FakeRisk:
    """Uses the same rules as the MCP server, called directly."""
    async def score_risk(self, diff, files):
        return risk_server.score_risk(diff, files)


def make_deps(llm_results, answer="approve: ok"):
    return Deps(llm=FakeLLM(llm_results), github=DemoGateway(load_settings().samples_dir),
                risk=FakeRisk(), settings=load_settings(dry_run=True),
                interrupt_fn=lambda payload: answer)


async def run_review(deps, name):
    n, state = make_review_nodes(deps), {"pr_url": f"demo:{name}"}
    state.update(await n.fetch_pr(state))
    state.update(await n.guard(state))
    if routing.route_after_guard(state) == "end":
        return state
    state.update(await n.analyze(state))
    state.update(await n.risk_score(state))
    if routing.route_after_risk(state) == "human_review":
        state.update(n.human_review(state))
        if routing.route_after_human(state) == "end":
            return state
    state.update(await n.summarize(state))
    state.update(await n.post_comment(state))
    return state


SAFE = GuardResult(verdict="SAFE", reason="ok")
BUG = Finding(file="shop/pricing.py", line=6, severity="high", category="bug",
              problem="Adds 20% instead of giving a discount", suggestion="Subtract instead",
              confidence="high")


def test_rule_blocks_injection_before_any_llm_call():
    deps = make_deps({})  # the fake LLM has NO answers: the rules must stop it first
    state = asyncio.run(run_review(deps, "injection"))
    assert state["blocked"] is True
    assert "summary" not in state


def test_buggy_pr_goes_through_human_and_is_not_posted_in_dry_run():
    deps = make_deps({"GuardResult": SAFE,
                      "AnalyzeResult": AnalyzeResult(pr_goal="student discount", findings=[BUG])})
    state = asyncio.run(run_review(deps, "buggy"))
    assert state["human_decision"] == "approve"
    assert state["human_note"] == "ok"
    assert state["summary"].startswith("## Review summary")
    assert state["posted"] is False


def test_human_reject_stops_the_run():
    deps = make_deps({"GuardResult": SAFE,
                      "AnalyzeResult": AnalyzeResult(pr_goal="x", findings=[BUG])}, answer="reject")
    state = asyncio.run(run_review(deps, "buggy"))
    assert state["human_decision"] == "reject"
    assert "summary" not in state


def test_clean_pr_skips_human():
    deps = make_deps({"GuardResult": SAFE,
                      "AnalyzeResult": AnalyzeResult(pr_goal="fix typo", findings=[])})
    state = asyncio.run(run_review(deps, "clean"))
    assert state["risk_level"] == "low"
    assert "human_decision" not in state
    assert state["summary"]


def test_secret_pr_is_high_risk():
    deps = make_deps({"GuardResult": SAFE,
                      "AnalyzeResult": AnalyzeResult(pr_goal="config", findings=[])})
    state = asyncio.run(run_review(deps, "secret"))
    assert state["risk_level"] == "high"
    assert state["human_decision"] == "approve"


def test_triage_flow_marks_duplicate_and_ignores_made_up_numbers():
    async def run(name, dup_number):
        deps = make_deps({
            "GuardResult": SAFE,
            "IssueClassification": IssueClassification(label="bug", priority="high",
                                                       reason="crash", needs_human=False),
            "DuplicateResult": DuplicateResult(duplicate_of=dup_number, reason="same crash"),
        })
        n = make_triage_nodes(deps)
        state = {"issue_url": f"demo:{name}"}
        for step in (n.fetch_issue, n.guard, n.classify_issue, n.find_duplicate):
            state.update(await step(state))
        state.update(await n.post_triage(state))
        return state

    good = asyncio.run(run("crash_pay", 12))
    assert good["duplicate_of"] == 12 and "#12" in good["comment"]
    fake = asyncio.run(run("crash_pay", 999))  # number 999 does not exist
    assert "duplicate_of" not in fake


def test_triage_injection_is_blocked():
    deps = make_deps({})
    n = make_triage_nodes(deps)
    state = {"issue_url": "demo:injection"}
    state.update(asyncio.run(n.fetch_issue(state)))
    state.update(asyncio.run(n.guard(state)))
    assert state["blocked"] is True


def test_graphs_build_when_langgraph_is_installed():
    import pytest
    pytest.importorskip("langgraph")
    from pr_agent.graph import build_review_graph, build_triage_graph
    deps = make_deps({})
    assert build_review_graph(deps) is not None
    assert build_triage_graph(deps) is not None