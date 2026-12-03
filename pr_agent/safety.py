"""safety.py - Shared injection check used by both graphs."""

from . import prompts
from .guard_rules import ml_detector_score, rule_check
from .schemas import GuardResult

ML_THRESHOLD = 0.8


async def check_text(llm, text: str):
    """Returns (is_injection, reason). Cheap rules first, then optional ML, then LLM."""
    hits = rule_check(text)
    if hits:
        return True, "Rule match: " + "; ".join(hits[:3])

    score = ml_detector_score(text)
    if score is not None and score >= ML_THRESHOLD:
        return True, f"Detector score {score:.2f}"

    snippet = text[:6000]
    result = await llm.with_structured_output(GuardResult).ainvoke(
        [("human", prompts.GUARD_PROMPT.format(text=snippet))]
    )
    return result.verdict == "INJECTION", result.reason
