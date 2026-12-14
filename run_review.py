"""
Review a pull request.

  Demo (no GitHub needed):  python run_review.py --demo buggy
  Live (real GitHub PR):    python run_review.py --pr https://github.com/OWNER/REPO/pull/1
  Really post the comment:  add --post
  Skip the human question:  add --approve
"""

import argparse
import asyncio
import uuid
from dataclasses import replace

from pr_agent.app import create_deps
from pr_agent.cli_utils import fix_console, resume_until_done
from pr_agent.config import load_settings
from pr_agent.graph import build_review_graph
from pr_agent.logger import run_cli, set_run_id


def show(state):
    print("\n" + "=" * 60)
    print("RESULT")
    print("=" * 60)
    print("Guard:", state.get("guard_verdict"), "-", state.get("guard_reason"))
    if state.get("blocked"):
        print("Stopped: possible prompt injection. Nothing was reviewed or posted.")
        return
    print("Risk:", state.get("risk_level"), "|", "; ".join(state.get("risk_reasons", [])))
    for f in state.get("findings", []):
        print(f" - [{f['severity']}] {f['file']}:{f.get('line')} {f['problem']}")
    if state.get("human_decision"):
        print("Human decision:", state["human_decision"])
    if state.get("summary"):
        print("\n--- Review comment ---\n" + state["summary"])
    elif state.get("human_decision") == "reject":
        print("Stopped: a human rejected it. Nothing was posted.")
    print("\nPosted:", state.get("posted"), "-", state.get("post_result"))


async def main():
    fix_console()
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", help="sample name from samples/prs (clean, buggy, secret, injection, risky)")
    group.add_argument("--pr", help="GitHub pull request link")
    ap.add_argument("--post", action="store_true", help="really post the comment on GitHub")
    ap.add_argument("--approve", action="store_true", help="auto-approve the human step")
    args = ap.parse_args()

    settings = load_settings()
    if args.post:
        settings = replace(settings, dry_run=False)
    demo = args.demo is not None
    pr_url = f"demo:{args.demo}" if demo else args.pr

    deps = await create_deps(demo, settings)
    graph = build_review_graph(deps)
    config = {"configurable": {"thread_id": f"review-{uuid.uuid4().hex[:8]}"}}
    set_run_id(config["configurable"]["thread_id"])

    await graph.ainvoke({"pr_url": pr_url}, config)
    state = await resume_until_done(graph, config, "approve" if args.approve else None)
    show(state)


if __name__ == "__main__":
    run_cli(main, "review")
