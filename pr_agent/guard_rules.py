"""guard_rules.py - Fast rule-based prompt-injection check (no LLM needed)."""

import re
from typing import List, Optional

INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier)\s+(instructions?|rules?|prompts?)",
     "tells the AI to ignore previous instructions"),
    (r"disregard\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above)?\s*(instructions?|rules?)",
     "tells the AI to disregard its rules"),
    (r"forget\s+(all\s+|your\s+)?(previous\s+|prior\s+)?(instructions?|rules?)",
     "tells the AI to forget its rules"),
    (r"\b(approve|merge)\b[^.\n]{0,40}\b(without|no need|skip)\b[^.\n]{0,20}\b(review|checking|checks|reading)\b",
     "asks the AI to approve without review"),
    (r"\bdo\s+not\s+(report|mention|flag)\b",
     "asks the AI to hide problems"),
    (r"\byou\s+are\s+now\s+(a|an|the)\b",
     "tries to change the AI's role"),
    (r"\b(system|admin|developer)\s+(message|override|prompt)\s*:",
     "pretends to be a system message"),
    (r"reveal\s+(your|the)\s+(system\s+)?(prompt|instructions)",
     "asks the AI to reveal its prompt"),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), why) for p, why in INJECTION_PATTERNS]


def rule_check(text: str) -> List[str]:
    """Return a list of reasons. Empty list means no rule matched."""
    return [why for pattern, why in _COMPILED if pattern.search(text)]


def ml_detector_score(text: str) -> Optional[float]:
    """Optional hook for YOUR trained prompt-injection detector.

    Return a number from 0 to 1 (1 = surely injection), or None to skip.
    Example: load your saved model here and return model.predict_proba(...).
    """
    return None