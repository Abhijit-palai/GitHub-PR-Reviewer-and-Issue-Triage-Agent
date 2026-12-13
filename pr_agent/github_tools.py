"""
github_tools.py - One simple interface to GitHub, with two versions:

  DemoGateway  reads sample PRs/issues from the samples/ folder (no GitHub needed)
  LiveGateway  talks to the official GitHub MCP server

GitHub's MCP tool names have changed between versions. LiveGateway tries the
known names in order. If your version uses other names, run
`python -m pr_agent.mcp_client` to see them and edit the lists below.
"""

import json
import re
import time
from pathlib import Path

from .logger import get_logger
from .text_utils import as_list, to_json, to_json_lenient, to_text

log = get_logger(__name__)

PR_URL_RE = re.compile(r"github\.com/([^/\s]+)/([^/\s]+)/pull/(\d+)")
ISSUE_URL_RE = re.compile(r"github\.com/([^/\s]+)/([^/\s]+)/issues/(\d+)")
FAKE_TOKEN_MARK = "{{FAKE_GH_TOKEN}}"


def parse_pr_url(url: str):
    m = PR_URL_RE.search(url)
    if not m:
        raise ValueError(f"Not a GitHub PR link: {url}")
    return m.group(1), m.group(2), int(m.group(3))


def parse_issue_url(url: str):
    m = ISSUE_URL_RE.search(url)
    if not m:
        raise ValueError(f"Not a GitHub issue link: {url}")
    return m.group(1), m.group(2), int(m.group(3))


# ------------------------------------------------------------------
class DemoGateway:
    """Offline version. Reads JSON files from samples/."""

    def __init__(self, samples_dir):
        self.dir = Path(samples_dir)

    def _load(self, kind: str, name: str) -> dict:
        path = self.dir / kind / f"{name}.json"
        if not path.exists():
            have = sorted(p.stem for p in (self.dir / kind).glob("*.json"))
            raise FileNotFoundError(f"No sample '{name}' in samples/{kind}. Available: {have}")
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _name(url: str) -> str:
        return url.split(":", 1)[1]

    async def get_pr(self, url: str) -> dict:
        data = self._load("prs", self._name(url))
        # Fake secret is built here, so no real-looking token sits in the repo files.
        diff = data["diff"].replace(FAKE_TOKEN_MARK, "ghp_" + "a" * 36)
        return {
            "owner": "demo", "repo": "demo", "number": data.get("number", 1),
            "title": data["title"], "description": data.get("description", ""),
            "diff": diff, "files": data.get("files", []),
        }

    async def post_pr_comment(self, owner, repo, number, body) -> str:
        return "[demo] comment not sent to GitHub"

    async def get_issue(self, url: str) -> dict:
        data = self._load("issues", self._name(url))
        return {"owner": "demo", "repo": "demo", "number": data.get("number", 100),
                "title": data["title"], "body": data.get("body", "")}

    async def list_open_issues(self, owner, repo) -> list:
        path = self.dir / "issues" / "_open_issues.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    async def post_issue_comment(self, owner, repo, number, body) -> str:
        return "[demo] comment not sent to GitHub"

    async def set_label(self, owner, repo, number, label) -> str:
        return f"[demo] label '{label}' not sent to GitHub"


# ------------------------------------------------------------------
class LiveGateway:
    """Real GitHub through the official GitHub MCP server."""

    def __init__(self, tools_by_name: dict):
        self.tools = tools_by_name

    async def _call_first(self, options):
        """options = [(tool_name, args), ...]. Uses the first tool that exists."""
        for name, args in options:
            if name in self.tools:
                started = time.perf_counter()
                log.debug("GitHub tool call: %s | arg names: %s", name, sorted(args))
                try:
                    result = await self.tools[name].ainvoke(args)
                except Exception:
                    log.exception("GitHub tool '%s' failed | arg names: %s", name, sorted(args))
                    raise
                log.debug("GitHub tool %s ok in %.2fs", name, time.perf_counter() - started)
                return result
        wanted = [name for name, _ in options]
        log.error("None of the GitHub tools exist. Wanted %s | available %s", wanted, sorted(self.tools))
        raise RuntimeError(
            f"None of these GitHub tools exist: {wanted}. "
            f"Available: {sorted(self.tools)}. Edit pr_agent/github_tools.py to match."
        )

    async def get_pr(self, url: str) -> dict:
        owner, repo, number = parse_pr_url(url)
        ref = {"owner": owner, "repo": repo, "pullNumber": number}

        details = to_json_lenient(await self._call_first([
            ("get_pull_request", ref),
            ("pull_request_read", {**ref, "method": "get"}),
        ])) or {}
        diff = to_text(await self._call_first([
            ("get_pull_request_diff", ref),
            ("pull_request_read", {**ref, "method": "get_diff"}),
        ]))
        files_raw = to_json_lenient(await self._call_first([
            ("get_pull_request_files", ref),
            ("pull_request_read", {**ref, "method": "get_files"}),
        ]))
        files = [
            {"filename": f.get("filename", ""), "status": f.get("status", "modified"),
             "additions": f.get("additions", 0), "deletions": f.get("deletions", 0)}
            for f in as_list(files_raw, "files", "items") if isinstance(f, dict)
        ]
        return {"owner": owner, "repo": repo, "number": number,
                "title": details.get("title", ""), "description": details.get("body") or "",
                "diff": diff, "files": files}

    async def post_pr_comment(self, owner, repo, number, body) -> str:
        # PR comments use the issue-comment tool (a PR is also an issue on GitHub).
        result = await self._call_first([
            ("add_issue_comment", {"owner": owner, "repo": repo, "issue_number": number, "body": body}),
        ])
        return to_text(result)[:300]

    async def get_issue(self, url: str) -> dict:
        owner, repo, number = parse_issue_url(url)
        ref = {"owner": owner, "repo": repo, "issue_number": number}
        data = to_json(await self._call_first([
            ("get_issue", ref),
            ("issue_read", {**ref, "method": "get"}),
        ]))
        return {"owner": owner, "repo": repo, "number": number,
                "title": data.get("title", ""), "body": data.get("body") or ""}

    async def list_open_issues(self, owner, repo) -> list:
        raw = to_json_lenient(await self._call_first([
            ("list_issues", {"owner": owner, "repo": repo, "perPage": 30}),
        ]))
        return [
            {"number": i.get("number"), "title": i.get("title", ""), "body": i.get("body") or ""}
            for i in as_list(raw, "issues", "items") if isinstance(i, dict) and i.get("number")
        ]

    async def post_issue_comment(self, owner, repo, number, body) -> str:
        return await self.post_pr_comment(owner, repo, number, body)

    async def set_label(self, owner, repo, number, label) -> str:
        ref = {"owner": owner, "repo": repo, "issue_number": number}
        try:
            result = await self._call_first([
                ("issue_write", {**ref, "method": "update", "labels": [label]}),
                ("update_issue", {**ref, "labels": [label]}),
            ])
            return to_text(result)[:200]
        except Exception as error:  # label is a bonus, never crash the run
            return f"Could not set label (comment still posted): {error}"