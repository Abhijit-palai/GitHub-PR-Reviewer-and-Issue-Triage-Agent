"""
Triage a GitHub issue.

  Demo (no GitHub needed):  python run_triage.py --demo crash_pay
  Live (real GitHub issue): python run_triage.py --issue https://github.com/OWNER/REPO/issues/1
  Really post and label:    add --post
  Skip the human question:  add --approve
"""

import argparse
import asyncio
import uuid
from dataclasses import replace

from pr_agent.app import create_deps
from pr_agent.cli_utils import fix_console, resume_until_done
from pr_agent.config import load_settings
from pr_agent.graph import build_triage_graph
from pr_agent.logger import run_cli, set_run_id


def show(state):
    print("\n" + "=" * 60)
    print("RESULT")
    print("=" * 60)
    print("Guard:", state.get("guard_verdict"), "-", state.get("guard_reason"))
    if state.get("blocked"):
        print("Stopped: possible prompt injection. Nothing was changed.")
        return
    print("Label:", state.get("label"), "| Priority:", state.get("priority"))
    print("Duplicate of:", state.get("duplicate_of"))
    if state.get("human_decision"):
        print("Human decision:", state["human_decision"])
    if state.get("comment"):
        print("\n--- Comment ---\n" + state["comment"])
    elif state.get("human_decision") == "reject":
        print("Stopped: a human rejected it. Nothing was posted.")
    print("\nPosted:", state.get("posted"), "-", state.get("post_result"))


async def main():
    fix_console()
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", help="sample name from samples/issues (crash_pay, how_to_email, export_pdf, dark_mode, injection)")
    group.add_argument("--issue", help="GitHub issue link")
    ap.add_argument("--post", action="store_true")
    ap.add_argument("--approve", action="store_true")
    args = ap.parse_args()

    settings = load_settings()
    if args.post:
        settings = replace(settings, dry_run=False)
    demo = args.demo is not None
    issue_url = f"demo:{args.demo}" if demo else args.issue

    deps = await create_deps(demo, settings)
    graph = build_triage_graph(deps)
    config = {"configurable": {"thread_id": f"triage-{uuid.uuid4().hex[:8]}"}}
    set_run_id(config["configurable"]["thread_id"])

    await graph.ainvoke({"issue_url": issue_url}, config)
    state = await resume_until_done(graph, config, "approve" if args.approve else None)
    show(state)


if __name__ == "__main__":
    run_cli(main, "triage")
