"""deps.py - Everything the nodes need, passed in (easy to fake in tests)."""

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class Deps:
    llm: Any
    github: Any
    risk: Any
    settings: Any
    interrupt_fn: Optional[Callable] = None  # tests can replace the human pause


def ask_human(deps: Deps, payload: dict):
    """Pause the graph and wait for a person (LangGraph interrupt)."""
    fn = deps.interrupt_fn
    if fn is None:
        from langgraph.types import interrupt as fn
    return fn(payload)