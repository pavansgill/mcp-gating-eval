"""Task loader — supports JSON (.json/.jsonl), markdown (.md), and YAML (.yaml/.yml)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Task:
    id: str
    prompt: str
    expected_tools: list[str] = field(default_factory=list)
    expected_answer: float | str | None = None
    tolerance: float = 0.001
    category: str = ""
    multi_step: bool = False


def load_tasks(path: str) -> list[Task]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Task file not found: {path}")
    suffix = p.suffix.lower()
    text = p.read_text(encoding="utf-8")
    if suffix == ".json":
        return _load_json_array(text, path)
    elif suffix == ".jsonl":
        return _load_jsonl(text, path)
    elif suffix == ".md":
        return _load_markdown(text)
    elif suffix in (".yaml", ".yml"):
        return _load_yaml(text)
    else:
        raise ValueError(
            f"Unsupported task file extension: {suffix} (use .json, .jsonl, .md, or .yaml)"
        )


# ── JSON / JSONL ───────────────────────────────────────────────────────────────


def _task_from_dict(item: dict[str, Any], index: int) -> Task:
    prompt = item.get("prompt", "")
    if not prompt:
        id_hint = item.get("id", f"index {index}")
        raise ValueError(f"Task {id_hint!r} is missing a 'prompt' field")

    task_id = item.get("id") or f"task_{index + 1}"

    raw_answer = item.get("expected_answer")
    if isinstance(raw_answer, (int, float)):
        expected_answer: float | str | None = float(raw_answer)
    elif isinstance(raw_answer, str):
        expected_answer = raw_answer
    else:
        expected_answer = None

    return Task(
        id=task_id,
        prompt=prompt,
        expected_tools=list(item.get("expected_tools", [])),
        expected_answer=expected_answer,
        tolerance=float(item.get("tolerance", 0.001)),
        category=item.get("category", ""),
        multi_step=bool(item.get("multi_step", False)),
    )


def _validate_ids(tasks: list[Task], source: str) -> None:
    seen: set[str] = set()
    for t in tasks:
        if t.id in seen:
            raise ValueError(f"Duplicate task id {t.id!r} in {source}")
        seen.add(t.id)


def _load_json_array(text: str, path: str) -> list[Task]:
    raw = json.loads(text)
    if not isinstance(raw, list):
        raise ValueError(f"{path}: JSON must be an array of task objects")
    tasks = [_task_from_dict(item, i) for i, item in enumerate(raw)]
    _validate_ids(tasks, path)
    return tasks


def _load_jsonl(text: str, path: str) -> list[Task]:
    tasks = []
    for i, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        tasks.append(_task_from_dict(item, i))
    _validate_ids(tasks, path)
    return tasks


# ── Markdown ───────────────────────────────────────────────────────────────────


def _parse_field(text: str, key: str) -> str | None:
    pattern = rf"\*\*{re.escape(key)}\*\*\s*:\s*(.+)"
    m = re.search(pattern, text, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _load_markdown(text: str) -> list[Task]:
    tasks: list[Task] = []
    sections = re.split(r"^##\s+", text, flags=re.MULTILINE)
    for section in sections[1:]:
        lines = section.strip().splitlines()
        if not lines:
            continue
        task_id = lines[0].strip()
        body = "\n".join(lines[1:]).strip()

        # Prompt: explicit field if present, else entire body
        prompt = _parse_field(body, "Prompt") or body
        if not prompt:
            continue

        raw_tools = _parse_field(body, "Expected Tools")
        expected_tools = (
            [t.strip() for t in re.split(r"[,;]", raw_tools) if t.strip()] if raw_tools else []
        )

        raw_answer = _parse_field(body, "Expected Answer")
        expected_answer: float | str | None = None
        if raw_answer is not None:
            try:
                expected_answer = float(raw_answer.replace(",", ""))
            except ValueError:
                expected_answer = raw_answer

        raw_tol = _parse_field(body, "Tolerance")
        tolerance = float(raw_tol) if raw_tol is not None else 0.001

        category = _parse_field(body, "Category") or ""

        raw_ms = _parse_field(body, "Multi-step")
        multi_step = raw_ms.lower() in ("true", "yes", "1") if raw_ms else False

        tasks.append(
            Task(
                id=task_id,
                prompt=prompt,
                expected_tools=expected_tools,
                expected_answer=expected_answer,
                tolerance=tolerance,
                category=category,
                multi_step=multi_step,
            )
        )
    return tasks


# ── YAML ───────────────────────────────────────────────────────────────────────


def _load_yaml(text: str) -> list[Task]:
    import yaml

    raw: list[dict[str, Any]] = yaml.safe_load(text)
    tasks = []
    for i, item in enumerate(raw):
        tasks.append(_task_from_dict(item, i))
    _validate_ids(tasks, "yaml input")
    return tasks
