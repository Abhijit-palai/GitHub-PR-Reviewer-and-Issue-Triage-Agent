"""config.py - All settings in one place. Secrets come from the .env file."""

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv



ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

GITHUB_TOKEN = os.getenv('GITHUB_TOKEN')

def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "y")


@dataclass(frozen=True)
class Settings:
    model_name: str
    github_token: str
    github_toolsets: str
    github_mcp_image: str
    dry_run: bool
    max_diff_lines: int
    max_diff_chars: int
    samples_dir: Path


def load_settings(**overrides) -> Settings:
    settings = Settings(
        model_name=os.getenv("MODEL_NAME", "anthropic:claude-sonnet-5-5"),
        github_token=os.getenv("GITHUB_TOKEN", GITHUB_TOKEN),
        github_toolsets=os.getenv("GITHUB_TOOLSETS", "pull_requests,issues,repos"),
        github_mcp_image=os.getenv("GITHUB_MCP_IMAGE", "ghcr.io/github/github-mcp-server"),
        dry_run=_env_bool("DRY_RUN", True),
        max_diff_lines=int(os.getenv("MAX_DIFF_LINES", "500")),
        max_diff_chars=int(os.getenv("MAX_DIFF_CHARS", "60000")),
        samples_dir=ROOT / "samples",
    )
    return replace(settings, **overrides) if overrides else settings
