"""
logger.py - One logging system for the WHOLE project.

What you get
------------
Every log line shows WHERE it came from:
    2026-12-01 10:15:02.481 | ERROR    | run=review-a1b2c3d4 | pr_agent/github_tools.py:97 | get_pr() | message

Every ERROR with an exception also prints two extra lines:
    >>> ERROR LOCATION: pr_agent/github_tools.py:97 in _call_first() -> code line | ValueError: ...
    >>> CALL PATH: run_review.py:58 main() -> pr_agent/graph.py ... -> pr_agent/github_tools.py:97 _call_first()

Files (folder: logs/)
    <name>.log        everything (DEBUG and up), e.g. review.log, triage.log, eval.log
    errors.log        only ERROR and CRITICAL, with the location lines  <- look here first
    risk_server.log   written by the custom MCP server (it is a separate process)

Secrets are masked (tokens, API keys, and the values of your *_KEY / *_TOKEN env vars).

Settings in .env
    LOG_LEVEL=WARNING        what is shown in the terminal (DEBUG, INFO, WARNING, ERROR)
    LOG_THIRD_PARTY=WARNING  noise level of other libraries (set DEBUG only when needed)
    LOG_DIR=logs             folder for the log files

Show the latest errors:   python -m pr_agent.logger
"""

import asyncio
import contextvars
import functools
import logging
import logging.handlers
import os
import re
import sys
import time
import traceback
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_DIR = ROOT / "logs"
_THIS_FILE = Path(__file__).resolve()

_run_id = contextvars.ContextVar("run_id", default="-")
_HANDLER_MARK = "_pr_agent_handler"

# Exceptions LangGraph uses to pause for a human. They are NOT errors.
_CONTROL_FLOW = {"GraphInterrupt", "NodeInterrupt", "GraphBubbleUp", "ParentCommand"}

log = logging.getLogger("pr_agent.logger")


# ----------------------------------------------------------------------
# 1. Hiding secrets
# ----------------------------------------------------------------------
_SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def _env_secrets() -> list:
    """Values of env vars like ANTHROPIC_API_KEY or GITHUB_TOKEN."""
    found = []
    for name, value in os.environ.items():
        if value and len(value) >= 8 and re.search(r"KEY|TOKEN|SECRET|PASSWORD", name, re.I):
            found.append((value, f"***{name}***"))
    return found


def redact(text: str, env_secrets=()) -> str:
    for value, label in env_secrets:
        text = text.replace(value, label)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("***SECRET***", text)
    return text


# ----------------------------------------------------------------------
# 2. Finding WHERE an error happened (file, line, folder)
# ----------------------------------------------------------------------
def _rel(path) -> str:
    """Path relative to the project folder, like pr_agent/graph.py"""
    p = Path(path)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return p.name


def _is_project_file(filename: str) -> bool:
    try:
        p = Path(filename).resolve()
        rel = p.relative_to(ROOT)
    except (ValueError, OSError):
        return False
    if p == _THIS_FILE:
        return False  # our own logging helpers are not the problem
    return not ({"site-packages", ".venv", "venv", "__pycache__"} & set(rel.parts))


def _leaf_exceptions(exc) -> list:
    """MCP / asyncio often wrap the real error inside an ExceptionGroup. Unwrap it."""
    inner = getattr(exc, "exceptions", None)
    if isinstance(inner, (tuple, list)) and inner:
        leaves = []
        for item in inner:
            leaves.extend(_leaf_exceptions(item))
        return leaves
    return [exc]


def describe_error(exc) -> str:
    """Two lines: where the error is, and the path of project calls that led to it."""
    lines = []
    for leaf in _leaf_exceptions(exc):
        frames = traceback.extract_tb(leaf.__traceback__)
        mine = [f for f in frames if _is_project_file(f.filename)]
        label = f"{type(leaf).__name__}: {leaf}"
        if mine:
            last = mine[-1]
            code = (last.line or "").strip()
            lines.append(
                f"ERROR LOCATION: {_rel(last.filename)}:{last.lineno} in {last.name}() "
                f"-> {code} | {label}"
            )
            path = " -> ".join(f"{_rel(f.filename)}:{f.lineno} {f.name}()" for f in mine)
            lines.append(f"CALL PATH: {path}")
        elif frames:
            last = frames[-1]
            lines.append(
                f"ERROR LOCATION (library code): {last.filename}:{last.lineno} in {last.name}() | {label}"
            )
        else:
            lines.append(f"ERROR LOCATION: no traceback available | {label}")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 3. Formatter, setup, hooks
# ----------------------------------------------------------------------
class ProjectFormatter(logging.Formatter):
    def __init__(self, fmt: str, env_secrets=()):
        super().__init__(fmt, datefmt="%Y-%m-%d %H:%M:%S")
        self._env_secrets = list(env_secrets)

    def format(self, record: logging.LogRecord) -> str:
        record.where = f"{_rel(record.pathname)}:{record.lineno}"
        record.run_id = _run_id.get()
        text = super().format(record)
        if record.exc_info and record.exc_info[1] is not None:
            text += "\n  >>> " + describe_error(record.exc_info[1]).replace("\n", "\n  >>> ")
        return redact(text, self._env_secrets)


def _level(name, default: int) -> int:
    if not name:
        return default
    value = getattr(logging, str(name).upper(), None)
    return value if isinstance(value, int) else default


def set_run_id(value: str) -> None:
    """Tag every following log line with this id (helps when many runs share a file)."""
    _run_id.set(value)


def _excepthook(exc_type, exc, tb):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    logging.getLogger("pr_agent.crash").critical("Uncaught exception", exc_info=(exc_type, exc, tb))


def setup_logging(name: str = "app", log_dir=None, console_level=None, install_hooks: bool = True) -> Path:
    """Call once at the start of a program. Returns the log folder."""
    load_dotenv(ROOT / ".env")
    folder = Path(log_dir or os.getenv("LOG_DIR") or DEFAULT_LOG_DIR)
    if not folder.is_absolute():
        folder = ROOT / folder
    folder.mkdir(parents=True, exist_ok=True)

    shutdown_logging()  # safe to call setup twice

    secrets = _env_secrets()
    long_fmt = "%(asctime)s.%(msecs)03d | %(levelname)-8s | run=%(run_id)s | %(where)s | %(funcName)s() | %(message)s"
    short_fmt = "%(levelname)-8s | %(where)s | %(funcName)s() | %(message)s"

    def rotating(file_name: str, level: int):
        handler = logging.handlers.RotatingFileHandler(
            folder / file_name, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        handler.setLevel(level)
        handler.setFormatter(ProjectFormatter(long_fmt, secrets))
        return handler

    console = logging.StreamHandler(sys.stderr)
    console.setLevel(_level(console_level or os.getenv("LOG_LEVEL"), logging.WARNING))
    console.setFormatter(ProjectFormatter(short_fmt, secrets))

    handlers = [rotating(f"{name}.log", logging.DEBUG), rotating("errors.log", logging.ERROR), console]
    root = logging.getLogger()
    for handler in handlers:
        setattr(handler, _HANDLER_MARK, True)
        root.addHandler(handler)

    root.setLevel(_level(os.getenv("LOG_THIRD_PARTY"), logging.WARNING))  # other libraries
    logging.getLogger("pr_agent").setLevel(logging.DEBUG)                # our code: everything
    logging.captureWarnings(True)
    if install_hooks:
        sys.excepthook = _excepthook

    log.info("Logging started | folder=%s | terminal level=%s | python=%s",
             folder, logging.getLevelName(console.level), sys.version.split()[0])
    return folder


def shutdown_logging() -> None:
    """Remove and close the handlers we added."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


# ----------------------------------------------------------------------
# 4. @log_step: logs start / end / failure of every graph node
# ----------------------------------------------------------------------
def _is_control_flow(exc: BaseException) -> bool:
    return any(cls.__name__ in _CONTROL_FLOW for cls in type(exc).__mro__)


def _short(value, limit: int = 120) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "...<cut>"


def _log_at(fn, level: int, msg: str, *args, exc_info=None) -> None:
    """Write a log line that points to the node function itself, not to this helper."""
    module = fn.__module__
    # Keep every step under the "pr_agent" logger so it always reaches the log files.
    logger = logging.getLogger(module if module.startswith("pr_agent") else f"pr_agent.{module}")
    if logger.isEnabledFor(level):
        code = fn.__code__
        record = logger.makeRecord(
            logger.name, level, code.co_filename, code.co_firstlineno,
            msg, args, exc_info, func=fn.__name__)
        logger.handle(record)


def _before(fn, step: str, call_args) -> None:
    state = call_args[0] if call_args and isinstance(call_args[0], dict) else {}
    _log_at(fn, logging.INFO, "START step=%s | state keys: %s", step, sorted(state))


def _after(fn, step: str, started: float, result) -> None:
    took = time.perf_counter() - started
    if isinstance(result, dict):
        _log_at(fn, logging.INFO, "END   step=%s in %.2fs | wrote keys: %s", step, took, sorted(result))
        for key, value in result.items():
            _log_at(fn, logging.DEBUG, "  %s.%s = %s", step, key, _short(value))
    else:
        _log_at(fn, logging.INFO, "END   step=%s in %.2fs", step, took)


def _failed(fn, step: str, started: float, exc: BaseException) -> None:
    took = time.perf_counter() - started
    if _is_control_flow(exc):
        _log_at(fn, logging.INFO, "PAUSED step=%s after %.2fs, waiting for a human", step, took)
    else:
        _log_at(fn, logging.ERROR, "FAILED step=%s after %.2fs | %s: %s",
                step, took, type(exc).__name__, exc, exc_info=(type(exc), exc, exc.__traceback__))


def log_step(name: str = None):
    """Put @log_step("name") above a node function (sync or async)."""

    def decorator(fn):
        step = name or fn.__name__

        if asyncio.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                _before(fn, step, args)
                started = time.perf_counter()
                try:
                    result = await fn(*args, **kwargs)
                except Exception as exc:
                    _failed(fn, step, started, exc)
                    raise
                _after(fn, step, started, result)
                return result

            return async_wrapper

        @functools.wraps(fn)
        def sync_wrapper(*args, **kwargs):
            _before(fn, step, args)
            started = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                _failed(fn, step, started, exc)
                raise
            _after(fn, step, started, result)
            return result

        return sync_wrapper

    return decorator


# ----------------------------------------------------------------------
# 5. run_cli: safe entry point for the command-line scripts
# ----------------------------------------------------------------------
def _loop_exception_handler(loop, context):
    exc = context.get("exception")
    logging.getLogger("pr_agent.asyncio").error(
        "Async problem: %s", context.get("message", "unknown"), exc_info=exc if exc else None)


def run_cli(async_main, name: str = "app") -> None:
    """Sets up logging, runs async_main(), and on a crash tells you exactly where."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    folder = setup_logging(name)

    async def runner():
        asyncio.get_running_loop().set_exception_handler(_loop_exception_handler)
        await async_main()

    try:
        asyncio.run(runner())
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as exc:  # includes ExceptionGroup from MCP / anyio
        logging.getLogger("pr_agent.crash").critical("Run crashed", exc_info=exc)
        print("\n" + "=" * 60)
        print("THE RUN FAILED")
        print("=" * 60)
        print(redact(describe_error(exc), _env_secrets()))
        print(f"\nFull details: {folder / 'errors.log'}")
        print("Show the latest errors with:  python -m pr_agent.logger")
        sys.exit(1)


# ----------------------------------------------------------------------
# 6. Show the latest errors:  python -m pr_agent.logger
# ----------------------------------------------------------------------
_RECORD_START = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} \|")


def recent_errors(count: int = 5, log_dir=None) -> list:
    path = Path(log_dir or os.getenv("LOG_DIR") or DEFAULT_LOG_DIR)
    if not path.is_absolute():
        path = ROOT / path
    path = path / "errors.log"
    if not path.exists():
        return []
    records, current = [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if _RECORD_START.match(line):
            if current:
                records.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        records.append(current)

    summaries = []
    for rec in records:
        keep = [rec[0]] + [ln.strip() for ln in rec[1:] if ">>>" in ln]
        summaries.append("\n".join(keep))
    return summaries[-count:]


if __name__ == "__main__":
    found = recent_errors(5)
    if not found:
        print("No errors logged yet (logs/errors.log not found or empty).")
    for item in found:
        print(item)
        print("-" * 60)
