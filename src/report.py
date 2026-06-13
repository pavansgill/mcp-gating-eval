"""Generate summary.md and summary.csv from results.jsonl.

Usage:
  python -m src.report [--results results/results.jsonl] [--out results/]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return rows


def _mean(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _pct(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "—"
    return f"{100 * numerator / denominator:.1f}%"


def generate(results_path: Path, out_dir: Path) -> None:
    rows = _load_jsonl(results_path)
    if not rows:
        print("No results found.", file=sys.stderr)
        return

    # Index by (model, mode)
    by_mm: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by_mm[(r["model"], r["mode"])].append(r)

    all_models = sorted({r["model"] for r in rows})
    all_modes = sorted({r["mode"] for r in rows})

    # ── 1. Accuracy table ──────────────────────────────────────────────────
    acc_rows: list[list[str]] = []
    for model in all_models:
        for mode in all_modes:
            group = by_mm[(model, mode)]
            if not group:
                continue
            scored_answer = [r for r in group if r.get("correct_answer") is not None]
            scored_tool = [r for r in group if r.get("correct_tool") is not None]
            correct_a = sum(1 for r in scored_answer if r["correct_answer"])
            correct_t = sum(1 for r in scored_tool if r["correct_tool"])
            acc_rows.append(
                [
                    model,
                    mode,
                    _pct(correct_a, len(scored_answer)),
                    _pct(correct_t, len(scored_tool)),
                    str(len(group)),
                ]
            )

    # ── 2. Context cost table ───────────────────────────────────────────────
    cost_rows: list[list[str]] = []
    for model in all_models:
        for mode in all_modes:
            group = by_mm[(model, mode)]
            if not group:
                continue
            prompt_toks = [r["prompt_tokens"] for r in group]
            total_toks = [r["total_tokens"] for r in group]
            cost_rows.append(
                [
                    model,
                    mode,
                    f"{_mean(prompt_toks):.0f}",
                    f"{_mean(total_toks):.0f}",
                ]
            )

    # ── 3. Latency table ────────────────────────────────────────────────────
    lat_rows: list[list[str]] = []
    for model in all_models:
        for mode in all_modes:
            group = by_mm[(model, mode)]
            if not group:
                continue
            turns = [r["n_llm_turns"] for r in group]
            wall = [r["wall_time_s"] for r in group]
            lat_rows.append(
                [
                    model,
                    mode,
                    f"{_mean(turns):.2f}",
                    f"{_mean(wall):.2f}s",
                ]
            )

    # ── 4. Toggle behavior ──────────────────────────────────────────────────
    tog_rows: list[list[str]] = []
    for model in all_models:
        toggle_runs = [r for r in rows if r["model"] == model and r["mode"] == "toggle"]
        if not toggle_runs:
            continue
        toggled_all_count = sum(1 for r in toggle_runs if r.get("toggled_all"))
        n_toggle_vals = [r["n_toggle_calls"] for r in toggle_runs]
        tog_rows.append(
            [
                model,
                _pct(toggled_all_count, len(toggle_runs)),
                f"{_mean(n_toggle_vals):.2f}",
                str(len(toggle_runs)),
            ]
        )

    # ── 5. Failure breakdown ────────────────────────────────────────────────
    fail_rows: list[list[str]] = []
    outcome_labels = ["ok", "wrong_answer", "wrong_tool", "max_turns", "error"]
    for mode in all_modes:
        mode_rows = [r for r in rows if r["mode"] == mode]
        counts = {o: sum(1 for r in mode_rows if r["outcome"] == o) for o in outcome_labels}
        fail_rows.append([mode] + [str(counts[o]) for o in outcome_labels])

    # ── Headline numbers ────────────────────────────────────────────────────
    headline_lines = _generate_headline(rows, all_modes)

    # ── Write markdown ──────────────────────────────────────────────────────
    md_lines = []
    md_lines.append("# MCP Gating Evaluation — Summary\n")
    md_lines.append("## Headline Numbers\n")
    md_lines.extend(headline_lines)
    md_lines.append("\n")

    md_lines.append("## 1. Accuracy\n")
    md_lines.append(
        _md_table(
            ["Model", "Mode", "Correct Answer %", "Correct Tool %", "N Runs"],
            acc_rows,
        )
    )

    md_lines.append("\n## 2. Context Cost (tokens per run)\n")
    md_lines.append(
        _md_table(
            ["Model", "Mode", "Mean Prompt Tokens", "Mean Total Tokens"],
            cost_rows,
        )
    )

    md_lines.append("\n## 3. Latency Proxy\n")
    md_lines.append(
        _md_table(
            ["Model", "Mode", "Mean LLM Turns", "Mean Wall Time"],
            lat_rows,
        )
    )

    md_lines.append("\n## 4. Toggle Behavior (toggle mode only)\n")
    md_lines.append(
        _md_table(
            ["Model", "% Toggled All", "Mean Toggle Calls", "N Runs"],
            tog_rows,
        )
    )

    md_lines.append("\n## 5. Failure Breakdown\n")
    md_lines.append(
        _md_table(
            ["Mode"] + outcome_labels,
            fail_rows,
        )
    )

    md_path = out_dir / "summary.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Wrote {md_path}")

    # ── Write CSV ───────────────────────────────────────────────────────────
    csv_path = out_dir / "summary.csv"
    csv_rows = []
    for model in all_models:
        for mode in all_modes:
            group = by_mm[(model, mode)]
            if not group:
                continue
            scored_answer = [r for r in group if r.get("correct_answer") is not None]
            scored_tool = [r for r in group if r.get("correct_tool") is not None]
            correct_a = sum(1 for r in scored_answer if r["correct_answer"])
            correct_t = sum(1 for r in scored_tool if r["correct_tool"])
            toggle_runs = [r for r in group if r["mode"] == "toggle"]
            csv_rows.append(
                {
                    "model": model,
                    "mode": mode,
                    "n_runs": len(group),
                    "correct_answer_pct": 100 * correct_a / len(scored_answer)
                    if scored_answer
                    else None,
                    "correct_tool_pct": 100 * correct_t / len(scored_tool) if scored_tool else None,
                    "mean_prompt_tokens": _mean([r["prompt_tokens"] for r in group]),
                    "mean_total_tokens": _mean([r["total_tokens"] for r in group]),
                    "mean_llm_turns": _mean([r["n_llm_turns"] for r in group]),
                    "mean_wall_time_s": _mean([r["wall_time_s"] for r in group]),
                    "toggled_all_pct": (
                        100 * sum(1 for r in toggle_runs if r.get("toggled_all")) / len(toggle_runs)
                        if toggle_runs
                        else None
                    ),
                    "mean_toggle_calls": _mean([r["n_toggle_calls"] for r in toggle_runs])
                    if toggle_runs
                    else None,
                }
            )

    with open(csv_path, "w", newline="") as f:
        if csv_rows:
            writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
            writer.writeheader()
            writer.writerows(csv_rows)
    print(f"Wrote {csv_path}")


def _generate_headline(rows: list[dict], all_modes: list[str]) -> list[str]:
    lines = []
    if "full" in all_modes and ("act" in all_modes or "toggle" in all_modes):

        def mean_tokens(mode: str) -> float:
            g = [r for r in rows if r["mode"] == mode]
            return _mean([r["total_tokens"] for r in g]) if g else 0.0

        full_tok = mean_tokens("full")
        for alt in ("act", "toggle"):
            if alt in all_modes:
                alt_tok = mean_tokens(alt)
                if full_tok > 0:
                    pct_diff = 100 * (full_tok - alt_tok) / full_tok
                    direction = "fewer" if pct_diff > 0 else "more"
                    lines.append(
                        f"- **{alt}** mode used **{abs(pct_diff):.1f}% {direction} total tokens** "
                        f"than **full** ({alt_tok:.0f} vs {full_tok:.0f} mean per run)."
                    )

    scored = [r for r in rows if r.get("correct_answer") is not None]
    if scored:
        by_mode_acc: dict[str, list[bool]] = defaultdict(list)
        for r in scored:
            by_mode_acc[r["mode"]].append(bool(r["correct_answer"]))
        for mode, vals in sorted(by_mode_acc.items()):
            pct = 100 * sum(vals) / len(vals)
            lines.append(
                f"- **{mode}** mode achieved **{pct:.1f}% correct answers** across all models."
            )

    return lines if lines else ["*(Run the full evaluation to see headline numbers.)*"]


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(cell)))

    def fmt_row(cells: list[str]) -> str:
        return "| " + " | ".join(str(c).ljust(w) for c, w in zip(cells, col_widths)) + " |"

    lines = [fmt_row(headers)]
    lines.append("| " + " | ".join("-" * w for w in col_widths) + " |")
    for row in rows:
        lines.append(fmt_row(row))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results/results.jsonl")
    parser.add_argument("--out", default="results")
    args = parser.parse_args()

    results_path = Path(args.results)
    out_dir = Path(args.out)
    out_dir.mkdir(exist_ok=True)

    if not results_path.exists():
        print(f"Results file not found: {results_path}", file=sys.stderr)
        sys.exit(1)

    generate(results_path, out_dir)


if __name__ == "__main__":
    main()
