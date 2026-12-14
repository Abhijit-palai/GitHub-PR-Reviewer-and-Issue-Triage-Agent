"""cli_utils.py - Helpers shared by the command-line scripts."""

import sys


def fix_console():
    """Avoid crashes on Windows consoles that cannot print some characters."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


async def resume_until_done(graph, config, auto_answer=None):
    """If the graph paused for a human, ask in the terminal and continue."""
    from langgraph.types import Command

    while True:
        snapshot = await graph.aget_state(config)
        if not snapshot.next:
            return snapshot.values
        payload = None
        for task in snapshot.tasks:
            if task.interrupts:
                payload = task.interrupts[0].value
                break
        if payload is None:
            return snapshot.values
        print(payload.get("message", "Approval needed."))
        if auto_answer:
            answer = auto_answer
            print(f"(auto answer: {answer})")
        else:
            answer = input("Your answer (approve / reject, optional note after ':'): ")
        await graph.ainvoke(Command(resume=answer), config)
        
        