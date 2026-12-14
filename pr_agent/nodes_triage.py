"""nodes_triage.py - The steps (nodes) of the issue triage graph."""

from types import SimpleNamespace

from . import prompts
from .deps import ask_human
from .safety import check_text
from .logger import get_logger, log_step
from .schemas import DuplicateResult, IssueClassification

log = get_logger(__name__)


def make_triage_nodes(deps):
    llm, github, cfg = deps.llm, deps.github, deps.settings

    @log_step("fetch_issue")
    async def fetch_issue(state):
        issue = await github.get_issue(state["issue_url"])
        print(f"[fetch_issue] {issue['title']!r}")
        return {"owner": issue["owner"], "repo": issue["repo"], "issue_number": issue["number"],
                "issue_title": issue["title"], "issue_body": issue["body"]}

    @log_step("guard")
    async def guard(state):
        injected, reason = await check_text(llm, f"{state['issue_title']}\n{state['issue_body']}")
        print(f"[guard] {'BLOCKED' if injected else 'safe'}: {reason}")
        log.info("guard verdict=%s reason=%s", "INJECTION" if injected else "SAFE", reason)
        return {"blocked": injected,
                "guard_verdict": "INJECTION" if injected else "SAFE",
                "guard_reason": reason}

    @log_step("classify_issue")
    async def classify_issue(state):
        prompt = prompts.CLASSIFY_ISSUE_PROMPT.format(
            title=state["issue_title"], body=state["issue_body"][:4000])
        res = await llm.with_structured_output(IssueClassification).ainvoke([("human", prompt)])
        print(f"[classify_issue] label={res.label} priority={res.priority}")
        return {"label": res.label, "priority": res.priority,
                "reason": res.reason, "needs_human": res.needs_human}

    @log_step("find_duplicate")
    async def find_duplicate(state):
        old = [i for i in await github.list_open_issues(state["owner"], state["repo"])
               if i.get("number") != state.get("issue_number")][:30]
        if not old:
            print("[find_duplicate] no other issues to compare")
            return {"duplicate_reason": "no other issues to compare"}
        old_text = "\n".join(f"#{i['number']}: {i['title']}\n{(i.get('body') or '')[:300]}" for i in old)
        new_text = f"Title: {state['issue_title']}\n{state['issue_body'][:1500]}"
        prompt = prompts.DUPLICATE_PROMPT.format(new_issue=new_text, old_issues=old_text)
        res = await llm.with_structured_output(DuplicateResult).ainvoke([("human", prompt)])
        valid = {i["number"] for i in old}
        number = res.duplicate_of if res.duplicate_of in valid else None  # ignore made-up numbers
        print(f"[find_duplicate] duplicate_of={number}")
        out = {"duplicate_reason": res.reason}
        if number:
            out["duplicate_of"] = number
        return out

    @log_step("human_review")
    def human_review(state):
        payload = {"message": prompts.triage_human_message(
            state.get("issue_url", ""), state.get("label", "?"), state.get("priority", "?"),
            state.get("duplicate_of"), state.get("reason", ""))}
        answer = ask_human(deps, payload)
        word, _, note = str(answer).partition(":")
        approved = word.strip().lower() in ("approve", "a", "yes", "y", "ok")
        return {"human_decision": "approve" if approved else "reject", "human_note": note.strip()}

    @log_step("post_triage")
    async def post_triage(state):
        lines = [
            "**Triage suggestion (AI agent)**",
            f"- Label: `{state.get('label')}`",
            f"- Priority: `{state.get('priority')}`",
            f"- Possible duplicate of: #{state['duplicate_of']}" if state.get("duplicate_of")
            else "- Possible duplicate: none found",
            f"- Why: {state.get('reason', '')}",
        ]
        if state.get("human_note"):
            lines.append(f"- Reviewer note: {state['human_note']}")
        comment = "\n".join(lines)
        if cfg.dry_run:
            print("[post_triage] DRY RUN - nothing posted. Use --post to really post.")
            return {"comment": comment, "posted": False, "post_result": "dry run, nothing posted"}
        result = await github.post_issue_comment(
            state["owner"], state["repo"], state["issue_number"], comment)
        label_result = await github.set_label(
            state["owner"], state["repo"], state["issue_number"], state["label"])
        print("[post_triage] posted")
        return {"comment": comment, "posted": True, "post_result": f"{result} | {label_result}"}

    return SimpleNamespace(
        fetch_issue=fetch_issue, guard=guard, classify_issue=classify_issue,
        find_duplicate=find_duplicate, human_review=human_review, post_triage=post_triage,
    )