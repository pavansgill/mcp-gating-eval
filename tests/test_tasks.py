"""Unit tests for src/tasks.py — no binary or API key required."""

import json
import textwrap

import pytest

from src.tasks import load_tasks


# ── helpers ────────────────────────────────────────────────────────────────────


def _write_tmp(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return str(p)


# ── JSON array ─────────────────────────────────────────────────────────────────


def test_json_minimal(tmp_path):
    f = _write_tmp(tmp_path, "t.json", json.dumps([{"id": "t1", "prompt": "hello"}]))
    tasks = load_tasks(f)
    assert len(tasks) == 1
    t = tasks[0]
    assert t.id == "t1"
    assert t.prompt == "hello"
    assert t.expected_tools == []
    assert t.expected_answer is None
    assert t.tolerance == 0.001
    assert t.category == ""
    assert t.multi_step is False


def test_json_all_fields(tmp_path):
    data = [
        {
            "id": "t1",
            "prompt": "p",
            "expected_tools": ["area_2d"],
            "expected_answer": 78.5,
            "tolerance": 0.01,
            "category": "geo",
            "multi_step": True,
        }
    ]
    f = _write_tmp(tmp_path, "t.json", json.dumps(data))
    tasks = load_tasks(f)
    t = tasks[0]
    assert t.expected_tools == ["area_2d"]
    assert t.expected_answer == pytest.approx(78.5)
    assert t.tolerance == pytest.approx(0.01)
    assert t.category == "geo"
    assert t.multi_step is True


def test_json_auto_id(tmp_path):
    data = [{"prompt": "first"}, {"prompt": "second"}]
    f = _write_tmp(tmp_path, "t.json", json.dumps(data))
    tasks = load_tasks(f)
    assert tasks[0].id == "task_1"
    assert tasks[1].id == "task_2"


def test_json_string_expected_answer(tmp_path):
    data = [{"id": "t1", "prompt": "p", "expected_answer": "0x1c"}]
    f = _write_tmp(tmp_path, "t.json", json.dumps(data))
    tasks = load_tasks(f)
    assert tasks[0].expected_answer == "0x1c"


def test_json_duplicate_id_raises(tmp_path):
    data = [{"id": "dup", "prompt": "a"}, {"id": "dup", "prompt": "b"}]
    f = _write_tmp(tmp_path, "t.json", json.dumps(data))
    with pytest.raises(ValueError, match="Duplicate task id"):
        load_tasks(f)


def test_json_missing_prompt_raises(tmp_path):
    data = [{"id": "t1"}]
    f = _write_tmp(tmp_path, "t.json", json.dumps(data))
    with pytest.raises(ValueError, match="missing a 'prompt'"):
        load_tasks(f)


def test_json_not_array_raises(tmp_path):
    f = _write_tmp(tmp_path, "t.json", json.dumps({"id": "t1", "prompt": "p"}))
    with pytest.raises(ValueError, match="array"):
        load_tasks(f)


# ── JSONL ──────────────────────────────────────────────────────────────────────


def test_jsonl_loads(tmp_path):
    lines = [
        json.dumps({"id": "a", "prompt": "first"}),
        json.dumps({"id": "b", "prompt": "second"}),
    ]
    f = _write_tmp(tmp_path, "t.jsonl", "\n".join(lines))
    tasks = load_tasks(f)
    assert [t.id for t in tasks] == ["a", "b"]


# ── Markdown ───────────────────────────────────────────────────────────────────


def test_markdown_explicit_prompt_field(tmp_path):
    md = textwrap.dedent("""\
        # Suite

        ## task_one
        **Prompt**: What is 2 + 2?
        **Expected Answer**: 4
        **Category**: arithmetic
    """)
    f = _write_tmp(tmp_path, "t.md", md)
    tasks = load_tasks(f)
    assert len(tasks) == 1
    assert tasks[0].prompt == "What is 2 + 2?"
    assert tasks[0].expected_answer == pytest.approx(4.0)


def test_markdown_body_as_prompt(tmp_path):
    md = textwrap.dedent("""\
        ## scenario_one
        A sprinkler covers a circular lawn of radius 5 m.
        How many square metres does it cover?
    """)
    f = _write_tmp(tmp_path, "t.md", md)
    tasks = load_tasks(f)
    assert len(tasks) == 1
    assert "sprinkler" in tasks[0].prompt


def test_markdown_multi_step(tmp_path):
    md = textwrap.dedent("""\
        ## ms_task
        **Prompt**: multi
        **Expected Tools**: area_2d, base_convert
        **Multi-step**: true
    """)
    f = _write_tmp(tmp_path, "t.md", md)
    tasks = load_tasks(f)
    assert tasks[0].multi_step is True
    assert tasks[0].expected_tools == ["area_2d", "base_convert"]


# ── YAML backward compat ───────────────────────────────────────────────────────


def test_yaml_loads(tmp_path):
    yml = textwrap.dedent("""\
        - id: y1
          prompt: "What is 3 + 3?"
          expected_answer: 6
          category: arithmetic
    """)
    f = _write_tmp(tmp_path, "t.yaml", yml)
    tasks = load_tasks(f)
    assert tasks[0].id == "y1"
    assert tasks[0].expected_answer == pytest.approx(6.0)


# ── Not found ──────────────────────────────────────────────────────────────────


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_tasks(str(tmp_path / "nonexistent.json"))
