"""
mcp_client.py  -  Connects the agent to its two MCP servers:
  1. GitHub MCP server  (official, runs in Docker)
  2. Your custom risk server (FastMCP, runs with Python)

Install first:
    pip install langchain-mcp-adapters python-dotenv
Docker must be installed and running.
"""

import asyncio
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

from config import load_settings

RISK_SERVER_PATH = Path(__file__).parent / "mcp_servers" / "risk_server.py"


def build_client() -> MultiServerMCPClient:
    s = load_settings()

    return MultiServerMCPClient(
        {
            "github": {
                "transport": "stdio",
                "command": "docker",
                "args": [
                    "run", "-i", "--rm",
                    "-e", "GITHUB_PERSONAL_ACCESS_TOKEN",
                    "-e", "GITHUB_TOOLSETS",
                    "ghcr.io/github/github-mcp-server",
                ],
                "env": {
                    "GITHUB_PERSONAL_ACCESS_TOKEN": s.github_token,
                    "GITHUB_TOOLSETS": s.github_toolsets,
                },
            },
            "risk": {
                "transport": "stdio",
                "command": sys.executable,  # the same Python you are running
                "args": [str(RISK_SERVER_PATH)],
            },
        }
    )


async def load_tools():
    """Returns all tools from both servers as LangChain tools."""
    client = build_client()
    return await client.get_tools()


if __name__ == "__main__":
    # Quick test: print every tool name the agent can use.
    tools = asyncio.run(load_tools())
    for t in tools:
        print("-", t.name)