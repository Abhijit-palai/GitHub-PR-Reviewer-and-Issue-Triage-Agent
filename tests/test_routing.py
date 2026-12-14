from pr_agent import routing


def test_blocked_pr_ends():
    assert routing.route_after_guard({"blocked": True}) == "end"
    assert routing.route_after_guard({"blocked": False}) == "analyze"


def test_low_risk_goes_straight_to_summary():
    assert routing.route_after_risk({"risk_level": "low", "findings": []}) == "summarize"


def test_high_risk_needs_human():
    assert routing.route_after_risk({"risk_level": "high", "findings": []}) == "human_review"


def test_serious_finding_needs_human():
    state = {"risk_level": "low", "findings": [{"severity": "high", "confidence": "high"}]}
    assert routing.route_after_risk(state) == "human_review"


def test_unsure_high_finding_does_not_force_human():
    state = {"risk_level": "low", "findings": [{"severity": "high", "confidence": "low"}]}
    assert routing.route_after_risk(state) == "summarize"


def test_cut_diff_needs_human():
    assert routing.route_after_risk({"risk_level": "low", "diff_truncated": True}) == "human_review"


def test_human_decision_routes():
    assert routing.route_after_human({"human_decision": "approve"}) == "summarize"
    assert routing.route_after_human({"human_decision": "reject"}) == "end"


def test_triage_routes():
    assert routing.route_after_triage_guard({"blocked": True}) == "end"
    assert routing.route_after_triage_guard({}) == "classify_issue"
    assert routing.route_after_duplicate({"needs_human": True}) == "human_review"
    assert routing.route_after_duplicate({"needs_human": False}) == "post_triage"
    assert routing.route_after_triage_human({"human_decision": "reject"}) == "end"