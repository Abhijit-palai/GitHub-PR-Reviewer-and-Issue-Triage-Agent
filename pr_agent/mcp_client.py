"""
mcp_client.py - Connects the agent to its MCP servers.

  risk    -> your custom FastMCP server (runs with Python, always used)
  github  -> official GitHub MCP server (runs in Docker, LIVE mode only)

Test it:   python -m pr_agent.mcp_client
"""

import asyncio
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

from .config import Settings, load_settings
from .logger import get_logger

log = get_logger(__name__)

RISK_SERVER_PATH = Path(__file__).parent / "mcp_servers" / "risk_server.py"


def server_config(settings: Settings, with_github: bool) -> dict:
    servers = {
        "risk": {
            "transport": "stdio",
            "command": sys.executable,  # the same Python you are running
            "args": [str(RISK_SERVER_PATH)],
            # MCP does not pass your whole environment, so pass what the server needs
            "env": {"MAX_DIFF_LINES": str(settings.max_diff_lines)},
        }
    }
    if with_github:
        if not settings.github_token:
            raise RuntimeError("GITHUB_TOKEN is missing. Add it to .env (or use --demo).")
        servers["github"] = {
            "transport": "stdio",
            "command": "docker",
            "args": [
                "run", "-i", "--rm",
                "-e", "GITHUB_PERSONAL_ACCESS_TOKEN",
                "-e", "GITHUB_TOOLSETS",
                settings.github_mcp_image,
            ],
            "env": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": settings.github_token,
                "GITHUB_TOOLSETS": settings.github_toolsets,
            },
        }
    return servers


async def load_tools(settings: Settings, with_github: bool):
    config = server_config(settings, with_github)
    log.info("Starting MCP servers: %s", sorted(config))
    try:
        client = MultiServerMCPClient(config)
        tools = await client.get_tools()
    except Exception:
        log.exception("Could not start or connect to the MCP servers %s", sorted(config))
        raise
    log.info("MCP tools loaded: %s", sorted(t.name for t in tools))
    return tools


if __name__ == "__main__":

    async def _show():
        settings = load_settings()
        live = bool(settings.github_token)
        print("Mode:", "risk + GitHub" if live else "risk only (no GITHUB_TOKEN set)")
        for tool in await load_tools(settings, with_github=live):
            print("-", tool.name)

    asyncio.run(_show())