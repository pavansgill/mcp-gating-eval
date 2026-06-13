"""Tests for answer extraction and scoring (metrics.py)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.metrics import extract_answer, score_answer, score_tools


# ── extract_answer: ANSWER sentinel ───────────────────────────────────────────


def test_sentinel_plain_number():
    assert extract_answer("The mean is six.\nANSWER: 6") == 6.0


def test_sentinel_takes_last_occurrence():
    text = "ANSWER: 5 was wrong, recomputing.\nANSWER: 7"
    assert extract_answer(text) == 7.0


def test_sentinel_hex_literal():
    assert extract_answer("Converting 28...\nANSWER: 0x1C") == "0x1c"


def test_sentinel_hex_without_prefix_kept_as_string():
    # Bare hex digits must not be shredded into a float by the digit regex.
    assert extract_answer("ANSWER: 1C") == "1C"


def test_sentinel_with_markdown_and_punctuation():
    assert extract_answer("ANSWER: **78.5398**.") == 78.5398


def test_sentinel_with_units_kept_as_string():
    # Not a pure number — keep verbatim; score_answer digs the number out.
    assert extract_answer("ANSWER: 84.85 m/s") == "84.85 m/s"


def test_sentinel_with_commas():
    assert extract_answer("ANSWER: 1,024") == 1024.0


# ── extract_answer: fallback without sentinel ─────────────────────────────────


def test_fallback_last_float():
    assert extract_answer("15 plus 27 equals 42.") == 42.0


def test_fallback_hex_beats_digit_fragments():
    # The original bug: float regex matched the "1" inside "0x1C".
    assert extract_answer("28 in hexadecimal is 0x1C.") == "0x1c"


def test_fallback_no_numbers_returns_text():
    assert extract_answer("I cannot determine that.") == "I cannot determine that."


def test_empty_text_returns_none():
    assert extract_answer("") is None


# ── score_answer ──────────────────────────────────────────────────────────────


def test_numeric_within_tolerance():
    assert score_answer(78.5398, 78.5398, 0.001)
    assert score_answer(78.54, 78.5398, 0.001)
    assert not score_answer(80.0, 78.5398, 0.001)


def test_numeric_from_string_with_units():
    assert score_answer("84.85 m/s", 84.8528, 0.001)


def test_numeric_accepts_hex_string():
    # Expected numeric 28, model answered with the hex literal.
    assert score_answer("0x1c", 28.0, 0.001)


def test_hex_expected_exact():
    assert score_answer("0x1c", "0x1c")
    assert score_answer("0x1C", "0x1c")


def test_hex_expected_without_prefix():
    assert score_answer("1C", "0x1c")
    assert score_answer("42", "0x42")


def test_hex_expected_rejects_wrong_value():
    # Decimal 66 is the right number but not the requested hex digits.
    assert not score_answer(66.0, "0x42")


def test_zero_expected_uses_absolute_tolerance():
    assert score_answer(0.0005, 0.0, 0.001)
    assert not score_answer(0.5, 0.0, 0.001)


def test_none_never_correct():
    assert not score_answer(None, 42.0)
    assert not score_answer(42.0, None)


# ── score_tools ───────────────────────────────────────────────────────────────


def test_single_step_any_match():
    assert score_tools(["toggle", "area_2d"], ["area_2d"])
    assert not score_tools(["volume_3d"], ["area_2d"])


def test_multi_step_requires_all():
    assert score_tools(
        ["area_2d", "rounding", "base_convert"], ["area_2d", "base_convert"], multi_step=True
    )
    assert not score_tools(["area_2d"], ["area_2d", "base_convert"], multi_step=True)


def test_empty_expected_skips():
    assert score_tools(["anything"], [])
