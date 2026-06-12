"""Answer extraction and scoring."""
from __future__ import annotations

import math
import re


# Matches floats including optional sign, commas, scientific notation
_FLOAT_RE = re.compile(
    r"[-+]?(?:\d{1,3}(?:,\d{3})*|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
)


def extract_answer(text: str) -> float | str | None:
    """Return the last float found in text, or the text stripped if no number."""
    if not text:
        return None
    matches = _FLOAT_RE.findall(text)
    if matches:
        try:
            return float(matches[-1].replace(",", ""))
        except ValueError:
            pass
    # Fallback: strip and return as string (for hex/string expected_answers)
    return text.strip()


def score_answer(
    extracted: float | str | None,
    expected: float | str | None,
    tolerance: float = 0.001,
) -> bool:
    if expected is None or extracted is None:
        return False

    # Numeric comparison
    if isinstance(expected, float):
        try:
            got = float(extracted) if not isinstance(extracted, float) else extracted
        except (ValueError, TypeError):
            return False
        if expected == 0:
            return abs(got) <= tolerance
        return abs(got - expected) / abs(expected) <= tolerance

    # String comparison: normalized substring match
    expected_str = str(expected).strip().lower()
    extracted_str = str(extracted).strip().lower()
    return expected_str in extracted_str or extracted_str in expected_str


def score_tools(
    tools_called: list[str],
    expected_tools: list[str],
    multi_step: bool = False,
) -> bool:
    """Return True if tool selection is correct.

    For multi-step tasks, all expected tools must appear in tools_called.
    For single tasks, at least one expected tool must appear.
    """
    if not expected_tools:
        return True  # no ground truth — skip
    called_set = set(tools_called)
    if multi_step:
        return all(t in called_set for t in expected_tools)
    return any(t in called_set for t in expected_tools)
