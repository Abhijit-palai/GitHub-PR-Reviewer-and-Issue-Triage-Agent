"""app.py - Builds everything the graphs need (LLM, MCP tools, GitHub access)."""

from .config import Settings
from .deps import Deps
from .github_tools import DemoGateway, LiveGateway
from .llm import get_llm
from .logger import get_logger
from .mcp_client import load_tools
from .risk_client import RiskClient

log = get_logger(__name__)


async def create_deps(demo: bool, settings: Settings) -> Deps:
    log.info(
        "Settings: mode=%s model=%s dry_run=%s github_token_set=%s max_diff_chars=%s",
        "demo" if demo else "live", settings.model_name, settings.dry_run,
        bool(settings.github_token), settings.max_diff_chars,
    )
    tools = await load_tools(settings, with_github=not demo)
    by_name = {t.name: t for t in tools}
    github = DemoGateway(settings.samples_dir) if demo else LiveGateway(by_name)
    return Deps(
        llm=get_llm(settings.model_name),
        github=github,
        risk=RiskClient(by_name),
        settings=settings,
    )