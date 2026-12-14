"""
check_project.py - Checks that your whole project is set up correctly.

Run from the project root:   python check_project.py

It checks: Python version, packages, files and folders, .env settings,
sample JSON files, .gitignore, and that every module imports without errors.
For each problem it tells you what to fix (and the file and line for import errors).
It never prints your secret keys.
"""

import ast
import importlib
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

problems = []   # things you must fix
warnings = []   # things worth a look


def ok(text):
    print(f"  OK    {text}")


def bad(text, fix):
    print(f"  FIX   {text}")
    problems.append(f"{text} -> {fix}")


def warn(text):
    print(f"  WARN  {text}")
    warnings.append(text)


def section(title):
    print(f"\n[{title}]")


# ---------------------------------------------------------------- 1. Python
section("1. Python version")
if sys.version_info >= (3, 11):
    ok(f"Python {sys.version.split()[0]} (3.11 or newer)")
else:
    bad(f"Python {sys.version.split()[0]} is too old",
        "install Python 3.11+ (the human-approval pause needs it)")

# ---------------------------------------------------------------- 2. Packages
section("2. Packages")
PACKAGES = {
    "langgraph": "langgraph", "langchain": "langchain",
    "langchain_anthropic": "langchain-anthropic",
    "langchain_mcp_adapters": "langchain-mcp-adapters",
    "mcp": "mcp[cli]", "pydantic": "pydantic",
    "dotenv": "python-dotenv", "pytest": "pytest",
}
for module, pip_name in PACKAGES.items():
    if importlib.util.find_spec(module):
        ok(module)
    else:
        bad(f"package '{module}' is not installed", f"pip install {pip_name}   (or: pip install -r requirements.txt)")
if not (ROOT / ".venv").exists() and sys.prefix == sys.base_prefix:
    warn("You are not inside a virtual environment (.venv). It is safer to use one.")

# ---------------------------------------------------------------- 3. Files
section("3. Files and folders")
EXPECTED = [
    "requirements.txt", ".env.example", ".gitignore", "pytest.ini", "README.md",
    "run_review.py", "run_triage.py",
    "pr_agent/__init__.py", "pr_agent/app.py", "pr_agent/cli_utils.py", "pr_agent/config.py",
    "pr_agent/deps.py", "pr_agent/github_tools.py", "pr_agent/graph.py",
    "pr_agent/guard_rules.py", "pr_agent/llm.py", "pr_agent/logger.py",
    "pr_agent/mcp_client.py", "pr_agent/nodes_review.py", "pr_agent/nodes_triage.py",
    "pr_agent/prompts.py", "pr_agent/risk_client.py", "pr_agent/routing.py",
    "pr_agent/safety.py", "pr_agent/schemas.py", "pr_agent/state.py", "pr_agent/text_utils.py",
    "pr_agent/mcp_servers/__init__.py", "pr_agent/mcp_servers/risk_server.py",
    "tests/test_flow_with_fakes.py", "tests/test_guard_rules.py", "tests/test_risk_tools.py",
    "tests/test_routing.py", "tests/test_logger.py", "tests/test_helpers.py",
    "eval/run_eval.py",
]
ALTERNATE_NAMES = {"tests/test_helpers.py": ["tests/test_helper.py"]}  # harmless spelling

missing = []
for rel in EXPECTED:
    if (ROOT / rel).exists():
        continue
    if any((ROOT / alt).exists() for alt in ALTERNATE_NAMES.get(rel, [])):
        warn(f"{rel} is named differently in your project (that is fine, pytest still finds it)")
        continue
    missing.append(rel)
if missing:
    for rel in missing:
        bad(f"missing file: {rel}", "create it or copy it from the project zip")
else:
    ok(f"all {len(EXPECTED)} expected files found")

for folder in ("samples/prs", "samples/issues"):
    if (ROOT / folder).is_dir():
        ok(f"{folder}/ exists")
    else:
        bad(f"missing folder: {folder}/", "copy the sample JSON files into it")

for script in ("run_review.py", "run_triage.py", "check_project.py"):
    path = ROOT / script
    if path.exists():
        try:
            ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as error:
            bad(f"syntax error in {script}:{error.lineno}", "fix that line (it is often a copy-paste problem)")

if (ROOT / "pr_agent" / "pr_agent").exists() or (ROOT / "pr-reviewer-agent").exists():
    bad("a folder is nested twice (pr_agent/pr_agent or pr-reviewer-agent/pr-reviewer-agent)",
        "move the files up one level so run_review.py sits next to the pr_agent folder")

# ---------------------------------------------------------------- 4. Settings
section("4. Settings (.env)")
env_path = ROOT / ".env"
if env_path.exists():
    ok(".env exists")
    try:
        from dotenv import load_dotenv
        load_dotenv(env_path)
    except ImportError:
        pass
    model = os.getenv("MODEL_NAME", "anthropic:claude-sonnet-5-5")
    provider = model.split(":", 1)[0] if ":" in model else "?"
    key_name = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY",
                "google_genai": "GOOGLE_API_KEY"}.get(provider)
    if key_name:
        value = os.getenv(key_name, "")
        if not value or value.startswith("your_"):
            bad(f"{key_name} is not filled in", "paste your real key into .env")
        else:
            ok(f"{key_name} is set (value hidden)")
    ok(f"MODEL_NAME = {model}")
    token = os.getenv("GITHUB_TOKEN", "")
    if not token or token.startswith("your_"):
        warn("GITHUB_TOKEN is empty. That is fine for demo mode, but live GitHub mode needs it.")
    else:
        ok("GITHUB_TOKEN is set (value hidden)")
    if os.getenv("DRY_RUN", "true").lower() != "true":
        warn("DRY_RUN is not 'true'. The agent WILL post comments on GitHub.")
else:
    bad(".env file not found", "copy .env.example to .env and fill in your key")

# ---------------------------------------------------------------- 5. Samples
section("5. Sample JSON files")
for kind, needed in (("prs", ("title", "diff", "files", "expected")), ("issues", ("title", "expected"))):
    folder = ROOT / "samples" / kind
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    if not files:
        bad(f"no JSON files in samples/{kind}/", "copy the sample files")
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            bad(f"samples/{kind}/{path.name} is not valid JSON ({error})", "re-copy the file")
            continue
        if path.name.startswith("_"):
            continue
        lost = [key for key in needed if key not in data]
        if lost:
            bad(f"samples/{kind}/{path.name} is missing keys {lost}", "re-copy the file")
        elif "ghp_" in json.dumps(data):
            bad(f"samples/{kind}/{path.name} contains a real-looking token", "use {{FAKE_GH_TOKEN}} instead")
    if files:
        ok(f"samples/{kind}: {len(files)} file(s) checked")
if not (ROOT / "samples" / "issues" / "_open_issues.json").exists():
    bad("samples/issues/_open_issues.json is missing", "copy it (the duplicate check uses it)")

# ---------------------------------------------------------------- 6. Git
section("6. Git safety")
gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8") if (ROOT / ".gitignore").exists() else ""
for entry in (".env", "__pycache__", "logs/"):
    if entry in gitignore:
        ok(f".gitignore contains {entry}")
    else:
        bad(f".gitignore is missing '{entry}'", f"add the line {entry} to .gitignore")

# ---------------------------------------------------------------- 7. Imports
section("7. Imports (does every module load?)")
MODULES = [
    "config", "schemas", "prompts", "state", "text_utils", "logger", "guard_rules", "safety",
    "deps", "routing", "risk_client", "github_tools", "nodes_review", "nodes_triage",
    "mcp_client", "llm", "graph", "app", "cli_utils", "mcp_servers.risk_server",
]
good = 0
for name in MODULES:
    full = f"pr_agent.{name}"
    try:
        importlib.import_module(full)
        good += 1
    except Exception as error:
        frames = [f for f in traceback.extract_tb(error.__traceback__)
                  if str(ROOT) in f.filename and "site-packages" not in f.filename
                  and not f.filename.endswith("check_project.py")]
        where = f" at {Path(frames[-1].filename).relative_to(ROOT).as_posix()}:{frames[-1].lineno}" if frames else ""
        if isinstance(error, ModuleNotFoundError) and (error.name or "").startswith("pr_agent"):
            hint = "a project file is missing or in the wrong folder (see section 3)"
        elif isinstance(error, ModuleNotFoundError):
            hint = "install the missing package (see section 2)"
        else:
            hint = "fix that line"
        bad(f"{full} failed{where}: {type(error).__name__}: {error}", hint)
if good == len(MODULES):
    ok(f"all {len(MODULES)} modules import fine")

# ---------------------------------------------------------------- Summary
print("\n" + "=" * 60)
if problems:
    print(f"{len(problems)} thing(s) to fix:\n")
    for i, item in enumerate(problems, 1):
        print(f" {i}. {item}")
else:
    print("No problems found. Next: pytest -q   then   python run_review.py --demo clean")
if warnings:
    print(f"\n{len(warnings)} warning(s) (not blocking).")
print("=" * 60)
sys.exit(1 if problems else 0)
