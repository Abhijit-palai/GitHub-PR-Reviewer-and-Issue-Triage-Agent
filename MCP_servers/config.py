"""
config.py  -  All settings in one place.

Secrets (tokens, keys) come from the .env file, never from the code.
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()  # reads the .env file into environment variables


def _require(name: str) -> str:
    """Stop early with a clear message if a key is missing."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Missing {name}. Copy .env.example to .env and fill it in."
        )
    return value


@dataclass(frozen=True)
class Settings:
    # --- Secrets ---
    github_token: str
    llm_api_key: str

    # --- Model ---
    model_name: str = os.getenv("MODEL_NAME", "claude-sonnet-4-5")

    # --- GitHub MCP server ---
    # Only turn on the tool groups we need (safer, and fewer tools for the LLM)
    github_toolsets: str = os.getenv("GITHUB_TOOLSETS", "pull_requests,issues,repos")

    # --- Safety switches ---
    # True  = the agent only PRINTS the review, it does not post it
    # False = the agent really posts comments on GitHub
    dry_run: bool = os.getenv("DRY_RUN", "true").lower() == "true"

    # --- Risk rules (used by the risk_score tool) ---
    max_diff_lines: int = int(os.getenv("MAX_DIFF_LINES", "500"))
    risky_paths: tuple = ("auth", "payment", "billing", "security", ".github/workflows")


def load_settings() -> Settings:
    return Settings(
        github_token=_require("GITHUB_TOKEN"),
        llm_api_key=_require("LLM_API_KEY"),
    )