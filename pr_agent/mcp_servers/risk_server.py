"""
risk_server.py  -  Your custom MCP server.

It gives the agent 3 tools:
  1. check_secrets(diff)               -> finds passwords / keys in NEW lines
  2. diff_stats(diff)                  -> counts files and changed lines
  3. score_risk(diff, changed_files)   -> low / medium / high with reasons

These tools use plain rules (regex and counting). No LLM is used here,
so the answers are fast, free, and always the same for the same input.

Install:   pip install "mcp[cli]"      (langchain-mcp-adapters already needs it)
Run alone: python risk_server.py       (mcp_client.py starts it for you)
"""

import os
import re
from typing import List, Optional

# ---------------------------------------------------------------
# Settings (can be changed with environment variables)
# ---------------------------------------------------------------
MAX_DIFF_LINES = int(os.getenv("MAX_DIFF_LINES", "500"))

RISKY_PATH_WORDS = ("auth", "login", "password", "payment", "billing",
                    "security", "crypto", "secret", ".github/workflows")

DEPENDENCY_FILES = ("requirements.txt", "package.json", "pyproject.toml",
                    "package-lock.json", "poetry.lock", "Dockerfile")

# Name of secret type -> pattern that finds it
SECRET_PATTERNS = {
    "AWS access key":      re.compile(r"AKIA[0-9A-Z]{16}"),
    "GitHub token":        re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "GitHub fine token":   re.compile(r"github_pat_[A-Za-z0-9_]{50,}"),
    "Slack token":         re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "Google API key":      re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "API key (sk- style)": re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    "Private key":         re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "Hardcoded password":  re.compile(
        r"""(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*["'][^"'\s]{6,}["']"""
    ),
}


# ---------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------
def _mask(text: str) -> str:
    """Show only the first 4 characters. Never return a full secret."""
    return text[:4] + "***" if len(text) > 4 else "***"


def _added_lines(diff: str):
    """Yield (line_number_in_diff, text) for lines the PR ADDS."""
    for number, line in enumerate(diff.splitlines(), start=1):
        if line.startswith("+") and not line.startswith("+++"):
            yield number, line[1:]


def _files_from_diff(diff: str) -> List[str]:
    return re.findall(r"^diff --git a/(.+?) b/", diff, flags=re.MULTILINE)


def _count_changes(diff: str):
    added = removed = 0
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return added, removed


# ---------------------------------------------------------------
# The tools (plain functions, so they are easy to test)
# ---------------------------------------------------------------
def check_secrets(diff: str) -> dict:
    """Look for passwords, API keys and tokens in the lines a PR adds.
    Returns the type and line number of each match, with the value masked."""
    findings = []
    for number, text in _added_lines(diff):
        for kind, pattern in SECRET_PATTERNS.items():
            match = pattern.search(text)
            if match:
                findings.append(
                    {"type": kind, "diff_line": number, "preview": _mask(match.group(0))}
                )
    return {"found": len(findings) > 0, "count": len(findings), "findings": findings}


def diff_stats(diff: str) -> dict:
    """Count changed files and lines in a diff."""
    added, removed = _count_changes(diff)
    files = _files_from_diff(diff)
    return {
        "files_changed": len(files),
        "lines_added": added,
        "lines_removed": removed,
        "total_changed_lines": added + removed,
        "files": files,
    }


def score_risk(diff: str, changed_files: Optional[List[str]] = None) -> dict:
    """Give the PR a risk level (low, medium, high) and explain why."""
    files = changed_files or _files_from_diff(diff)
    added, removed = _count_changes(diff)
    total = added + removed

    score = 0
    reasons = []

    # 1. Secrets: always high risk
    secrets = check_secrets(diff)
    if secrets["found"]:
        score += 10
        reasons.append(f"{secrets['count']} possible secret(s) added")

    # 2. Big change
    if total > MAX_DIFF_LINES:
        score += 3
        reasons.append(f"Large change: {total} lines (limit {MAX_DIFF_LINES})")
    elif total > MAX_DIFF_LINES // 2:
        score += 1
        reasons.append(f"Medium-size change: {total} lines")

    # 3. Many files
    if len(files) > 15:
        score += 2
        reasons.append(f"Touches {len(files)} files")

    # 4. Sensitive areas
    risky = [f for f in files if any(w in f.lower() for w in RISKY_PATH_WORDS)]
    if risky:
        score += 3
        reasons.append("Sensitive files: " + ", ".join(risky[:3]))

    # 5. Dependency or build files
    deps = [f for f in files if f.split("/")[-1] in DEPENDENCY_FILES]
    if deps:
        score += 2
        reasons.append("Dependency or build file changed: " + ", ".join(deps[:3]))

    # 6. Tests only removed, none added
    test_files = [f for f in files if "test" in f.lower()]
    if test_files and added == 0 and removed > 0:
        score += 2
        reasons.append("Tests were removed without new code or tests")

    if score >= 5:
        level = "high"
    elif score >= 2:
        level = "medium"
    else:
        level = "low"

    if not reasons:
        reasons.append("Small change, no sensitive areas found")

    return {"risk_level": level, "score": score, "reasons": reasons}


# ---------------------------------------------------------------
# Start the MCP server
# ---------------------------------------------------------------
def build_server():
    from mcp.server.fastmcp import FastMCP  # imported here so tests need no MCP install

    server = FastMCP("risk-server")
    server.tool()(check_secrets)
    server.tool()(diff_stats)
    server.tool()(score_risk)
    return server


if __name__ == "__main__":
    build_server().run()  # talks over stdio, which mcp_client.py expects
