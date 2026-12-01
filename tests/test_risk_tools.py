"""Tests for the custom MCP risk tools. Run: pytest -q"""

from pr_agent.mcp_servers.risk_server import check_secrets, diff_stats, score_risk

# Fake secrets are built from pieces so GitHub's secret scanner does not block your push.
FAKE_GH_TOKEN = "ghp_" + "a" * 36
FAKE_AWS_KEY = "AKIA" + "B" * 16


def make_diff(path, added, removed=None):
    removed = removed or []
    lines = [f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", "@@ -1 +1 @@"]
    lines += [f"-{x}" for x in removed] + [f"+{x}" for x in added]
    return "\n".join(lines)


def test_finds_github_token_and_masks_it():
    result = check_secrets(make_diff("app/config.py", [f'TOKEN = "{FAKE_GH_TOKEN}"']))
    assert result["found"] is True
    assert FAKE_GH_TOKEN not in str(result)


def test_finds_aws_key():
    assert check_secrets(make_diff("deploy.py", [f"key = '{FAKE_AWS_KEY}'"]))["found"] is True


def test_ignores_removed_secret_lines():
    diff = make_diff("app.py", ["x = 1"], removed=[f'TOKEN = "{FAKE_GH_TOKEN}"'])
    assert check_secrets(diff)["found"] is False


def test_clean_diff_has_no_secrets():
    assert check_secrets(make_diff("utils.py", ["def add(a, b):", "    return a + b"]))["found"] is False


def test_diff_stats_counts_lines():
    stats = diff_stats(make_diff("utils.py", ["a", "b", "c"], removed=["old"]))
    assert (stats["lines_added"], stats["lines_removed"], stats["files_changed"]) == (3, 1, 1)


def test_small_safe_change_is_low_risk():
    assert score_risk(make_diff("README.md", ["Fix typo"]))["risk_level"] == "low"


def test_secret_makes_it_high_risk():
    assert score_risk(make_diff("app/config.py", [f'TOKEN = "{FAKE_GH_TOKEN}"']))["risk_level"] == "high"


def test_payment_file_is_at_least_medium():
    assert score_risk(make_diff("src/payment/charge.py", ["amount = amount * 2"]))["risk_level"] in ("medium", "high")


def test_huge_change_in_sensitive_area_is_high():
    diff = make_diff("src/auth/login.py", [f"line {i}" for i in range(600)])
    assert score_risk(diff)["risk_level"] == "high"
