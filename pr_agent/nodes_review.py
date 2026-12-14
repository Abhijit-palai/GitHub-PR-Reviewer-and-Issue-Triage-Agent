"""nodes_review.py - The steps (nodes) of the PR review graph."""

import json
from types import SimpleNamespace

from . import prompts
from .deps import ask_human
from .safety import check_text
from .schemas import AnalyzeResult
from .logger import get_logger, log_step
from .text_utils import message_text

log = get_logger(__name__)

FOOTER = "\n\n---\n_Automated first-pass review by an AI agent. A human makes the final decision._"


def _added_lines(diff: str) -> str:
    return "\n".join(
        line[1:] for line in diff.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )


def make_review_nodes(deps):
    llm, github, risk, cfg = deps.llm, deps.github, deps.risk, deps.settings

    @log_step("fetch_pr")
    async def fetch_pr(state):
        pr = await github.get_pr(state["pr_url"])
        print(f"[fetch_pr] {pr['title']!r} ({len(pr['files'])} files)")
        return {
            "owner": pr["owner"], "repo": pr["repo"], "pr_number": pr["number"],
            "pr_title": pr["title"], "pr_description": pr["description"],
            "diff": pr["diff"], "files": pr["files"],
        }

    @log_step("guard")
    async def guard(state):
        text = f"{state['pr_title']}\n{state['pr_description']}\n{_added_lines(state['diff'])}"
        injected, reason = await check_text(llm, text)
        print(f"[guard] {'BLOCKED' if injected else 'safe'}: {reason}")
        log.info("guard verdict=%s reason=%s", "INJECTION" if injected else "SAFE", reason)
        return {
            "blocked": injected,
            "guard_verdict": "INJECTION" if injected else "SAFE",
            "guard_reason": reason,
        }

    @log_step("analyze")
    async def analyze(state):
        diff = state["diff"]
        truncated = len(diff) > cfg.max_diff_chars
        if truncated:
            diff = diff[: cfg.max_diff_chars] + "\n... [diff cut: too long] ..."
        file_context = "\n".join(
            f"- {f['filename']} ({f.get('status', 'modified')}, "
            f"+{f.get('additions', 0)} -{f.get('deletions', 0)})"
            for f in state.get("files", [])
        ) or "No file list available."
        messages = [
            ("system", prompts.ANALYZE_SYSTEM),
            ("human", prompts.ANALYZE_HUMAN.format(
                pr_title=state["pr_title"], pr_description=state["pr_description"],
                file_context=file_context, diff=diff)),
        ]
        result = await llm.with_structured_output(AnalyzeResult).ainvoke(messages)
        findings = [f.model_dump() for f in result.findings]
        print(f"[analyze] goal: {result.pr_goal} | {len(findings)} finding(s)")
        return {"pr_goal": result.pr_goal, "findings": findings, "diff_truncated": truncated}

    @log_step("risk_score")
    async def risk_score(state):
        files = [f["filename"] for f in state.get("files", [])]
        res = await risk.score_risk(state["diff"], files)
        reasons = list(res.get("reasons", []))
        if state.get("diff_truncated"):
            reasons.append("Diff was too long, the AI saw only part of it")
        print(f"[risk_score] {res['risk_level']} (points {res['score']}): {'; '.join(reasons)}")
        log.info("risk level=%s points=%s reasons=%s", res["risk_level"], res["score"], reasons)
        return {"risk_level": res["risk_level"], "risk_points": res["score"], "risk_reasons": reasons}

    @log_step("human_review")
    def human_review(state):
        payload = {
            "message": prompts.human_review_message(
                state.get("pr_url", ""), state.get("risk_level", "?"),
                state.get("risk_reasons", []), len(state.get("findings", []))),
            "risk_level": state.get("risk_level"),
        }
        answer = ask_human(deps, payload)
        word, _, note = str(answer).partition(":")
        approved = word.strip().lower() in ("approve", "a", "yes", "y", "ok")
        return {"human_decision": "approve" if approved else "reject", "human_note": note.strip()}

    @log_step("summarize")
    async def summarize(state):
        prompt = prompts.SUMMARIZE_PROMPT.format(
            pr_goal=state.get("pr_goal", ""),
            risk_level=state.get("risk_level", "unknown"),
            risk_reasons="; ".join(state.get("risk_reasons", [])) or "none",
            findings=json.dumps(state.get("findings", []), indent=2),
            human_note=state.get("human_note", "") or "none",
        )
        reply = await llm.ainvoke([("human", prompt)])
        return {"summary": message_text(reply).strip() + FOOTER}

    @log_step("post_comment")
    async def post_comment(state):
        if cfg.dry_run:
            print("[post_comment] DRY RUN - nothing posted. Use --post to really post.")
            return {"posted": False, "post_result": "dry run, nothing posted"}
        result = await github.post_pr_comment(
            state["owner"], state["repo"], state["pr_number"], state["summary"])
        print("[post_comment] posted")
        return {"posted": True, "post_result": result}

    return SimpleNamespace(
        fetch_pr=fetch_pr, guard=guard, analyze=analyze, risk_score=risk_score,
        human_review=human_review, summarize=summarize, post_comment=post_comment,
    )