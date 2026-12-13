"""risk_client.py - Calls the tools of YOUR custom MCP risk server."""

import time

from .logger import get_logger
from .text_utils import to_json

log = get_logger(__name__)


class RiskClient:
    def __init__(self, tools_by_name: dict):
        missing = [n for n in ("score_risk", "check_secrets") if n not in tools_by_name]
        if missing:
            log.error("Risk MCP tools not found: %s | found: %s", missing, sorted(tools_by_name))
            raise RuntimeError(
                f"Risk MCP tools not found: {missing}. Found: {sorted(tools_by_name)}"
            )
        self._tools = tools_by_name

    async def _call(self, tool: str, args: dict) -> dict:
        started = time.perf_counter()
        log.debug("MCP risk tool call: %s | diff chars: %s", tool, len(args.get("diff", "")))
        try:
            result = to_json(await self._tools[tool].ainvoke(args))
        except Exception:
            log.exception("MCP risk tool '%s' failed", tool)
            raise
        log.debug("MCP risk tool %s ok in %.2fs", tool, time.perf_counter() - started)
        return result

    async def score_risk(self, diff: str, changed_files: list) -> dict:
        return await self._call("score_risk", {"diff": diff, "changed_files": changed_files})

    async def check_secrets(self, diff: str) -> dict:
        return await self._call("check_secrets", {"diff": diff})