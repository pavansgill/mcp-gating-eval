"""Answer extraction and scoring."""
from __future__ import annotations

import re


# Matches floats including optional sign, commas, scientific notation
_FLOAT_RE = re.compile(
    r"[-+]?(?:\d{1,3}(?:,\d{3})*|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
)

# Final-answer sentinel the mode system prompts instruct models to emit.
_ANSWER_RE = re.compile(r"ANSWER\s*[:=]\s*(.+)", re.IGNORECASE)

# Hex literals like 0x1C — must be checked before the float regex, which would
# otherwise match the bare digits inside and extract garbage (e.g. 1.0 from "0x1C").
_HEX_RE = re.compile(r"[-+]?0[xX][0-9a-fA-F]+")


def _clean_segment(segment: str) -> str:
    """Strip markdown emphasis, quotes, and trailing punctuation from an answer."""
    prev = None
    s = segment.strip()
    while s != prev:
        prev = s
        s = s.strip("*_`'\"").rstrip(".,;: \t").strip()
    return s


def extract_answer(text: str) -> float | str | None:
    """Extract the final answer from the model's last message.

    If the model followed the `ANSWER: <value>` instruction (see modes.py),
    the value is taken from the last such line: a hex literal or pure number
    is parsed, anything else is kept verbatim as a string (so hex digits
    without a 0x prefix, or values with trailing units, survive for scoring).

    Without a sentinel, falls back to the last hex literal in the text, then
    the last float, then the stripped text itself.
    """
    if not text:
        return None

    sentinel_matches = _ANSWER_RE.findall(text)
    if sentinel_matches:
        segment = _clean_segment(sentinel_matches[-1])
        hex_match = _HEX_RE.search(segment)
        if hex_match:
            return hex_match.group().lower()
        if _FLOAT_RE.fullmatch(segment):
            return float(segment.replace(",", ""))
        return segment

    hex_matches = _HEX_RE.findall(text)
    if hex_matches:
        return hex_matches[-1].lower()
    float_matches = _FLOAT_RE.findall(text)
    if float_matches:
        try:
            return float(float_matches[-1].replace(",", ""))
        except ValueError:
            pass
    return text.strip()


def _to_number(value: float | str) -> float | None:
    """Coerce an extracted value to a number.

    Accepts plain floats, hex literals, and strings with trailing units
    (e.g. "84.85 m/s" → 84.85).
    """
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    try:
        return float(s.replace(",", ""))
    except ValueError:
        pass
    if _HEX_RE.fullmatch(s):
        return float(int(s, 16))
    m = _FLOAT_RE.search(s)
    if m:
        try:
            return float(m.group().replace(",", ""))
        except ValueError:
            pass
    return None


def _hex_digits(value: str) -> str | None:
    """Normalize a hex-looking string to bare lowercase digits, else None."""
    s = value.strip().lower()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.removeprefix("0x")
    if s and all(c in "0123456789abcdef" for c in s):
        return s
    return None


def score_answer(
    extracted: float | str | None,
    expected: float | str | None,
    tolerance: float = 0.001,
) -> bool:
    if expected is None or extracted is None:
        return False

    # Numeric comparison
    if isinstance(expected, float):
        got = _to_number(extracted)
        if got is None:
            return False
        if expected == 0:
            return abs(got) <= tolerance
        return abs(got - expected) / abs(expected) <= tolerance

    # String comparison: normalized substring match
    expected_str = str(expected).strip().lower()
    extracted_str = str(extracted).strip().lower()
    if expected_str in extracted_str or extracted_str in expected_str:
        return True

    # Hex equivalence: when the expected answer is a hex literal, accept the
    # same digits with or without the 0x prefix (e.g. "1C", "0x1c", "1c.0").
    if _HEX_RE.fullmatch(expected_str):
        expected_digits = _hex_digits(expected_str)
        extracted_digits = _hex_digits(extracted_str)
        return expected_digits is not None and expected_digits == extracted_digits

    return False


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
