"""text_utils.py - Small helpers to read what MCP tools and LLMs return."""

import json
from typing import Any


def to_text(result: Any) -> str:
    """MCP tools may return a string, a list of content blocks, or a tuple."""
    if isinstance(result, str):
        return result
    if isinstance(result, tuple) and result:
        return to_text(result[0])
    if isinstance(result, list):
        parts = []
        for item in result:
            if isinstance(item, dict):
                parts.append(str(item.get("text", "")))
            elif hasattr(item, "text"):
                parts.append(str(item.text))
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p)
    if isinstance(result, dict):
        return json.dumps(result)
    return str(result)


def to_json(result: Any) -> Any:
    if isinstance(result, dict):
        return result
    text = to_text(result)
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError(f"Expected JSON from the tool but got: {text[:200]!r}")


def to_json_lenient(result: Any) -> Any:
    try:
        return to_json(result)
    except ValueError:
        return None


def message_text(message: Any) -> str:
    """Get plain text from an LLM reply (content can be text or blocks)."""
    content = getattr(message, "content", message)
    return content if isinstance(content, str) else to_text(content)


def as_list(data: Any, *keys: str) -> list:
    """Find a list inside tool output that is either a list or {key: list}."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            if isinstance(data.get(key), list):
                return data[key]
    return []
