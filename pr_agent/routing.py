"""routing.py - The decisions (conditional edges). Plain functions, easy to test."""

from .logger import get_logger

log = get_logger(__name__)


def route_after_guard(state) -> str:
    choice = "end" if state.get("blocked") else "analyze"
    log.info("route_after_guard -> %s (blocked=%s)", choice, state.get("blocked"))
    return choice


def route_after_risk(state) -> str:
    findings = state.get("findings") or []
    serious = any(
        f.get("severity") == "high" and f.get("confidence") != "low" for f in findings
    )
    needs_human = state.get("risk_level") == "high" or serious or bool(state.get("diff_truncated"))
    choice = "human_review" if needs_human else "summarize"
    log.info("route_after_risk -> %s (risk=%s, serious_finding=%s, diff_truncated=%s)",
             choice, state.get("risk_level"), serious, state.get("diff_truncated"))
    return choice


def route_after_human(state) -> str:
    choice = "summarize" if state.get("human_decision") == "approve" else "end"
    log.info("route_after_human -> %s (decision=%s)", choice, state.get("human_decision"))
    return choice


# ---- issue triage ----
def route_after_triage_guard(state) -> str:
    choice = "end" if state.get("blocked") else "classify_issue"
    log.info("route_after_triage_guard -> %s (blocked=%s)", choice, state.get("blocked"))
    return choice


def route_after_duplicate(state) -> str:
    choice = "human_review" if state.get("needs_human") else "post_triage"
    log.info("route_after_duplicate -> %s (needs_human=%s)", choice, state.get("needs_human"))
    return choice


def route_after_triage_human(state) -> str:
    choice = "post_triage" if state.get("human_decision") == "approve" else "end"
    log.info("route_after_triage_human -> %s (decision=%s)", choice, state.get("human_decision"))
    return choice