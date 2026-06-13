"""Analyze the gating sweep into auditable tables + a machine-readable JSON.

This is the single source of truth for every number in FINDINGS.md and every value
plotted by charts.py. Nothing downstream recomputes — they read results/analysis.json.

Usage:
  python scripts/analyze.py [--results results/results.jsonl] [--out results]
  python scripts/analyze.py --exclude-broken   # drop Llama-4-Maverick toggle rows

The framing is unbiased by construction: headline cuts are the non-Anthropic models;
Anthropic is reported as a separate, clearly-labeled group. No model is crowned a winner.
"""

from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

MODES = ["full", "toggle", "act"]
# Multi-step task ids (must call several tools in sequence).
MULTI_STEP = {
    "multi_area_then_hex",
    "multi_mean_then_choose",
    "multi_convert_then_sqrt",
    "multi_mean_then_cube",
    "multi_gcd_choose_hex",
}
# Known-broken: Llama-4-Maverick never calls the toggle tool (0 toggle calls), so its
# toggle-mode rows measure a harness/model incompatibility, not the gating strategy.
BROKEN_TOGGLE = {"meta-llama/llama-4-maverick"}


def is_anthropic(model: str) -> bool:
    return model.startswith("anthropic/")


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_pricing(path: Path) -> dict[str, tuple[float, float]]:
    raw = json.loads(path.read_text())
    return {k: tuple(v) for k, v in raw.items() if not k.startswith("_")}


def _mean(xs: list[float]) -> float:
    return st.mean(xs) if xs else float("nan")


def _pct_true(xs: list[bool]) -> float:
    """Percentage of True among non-None booleans."""
    vals = [x for x in xs if x is not None]
    return 100 * sum(vals) / len(vals) if vals else float("nan")


def dollar_cost(row: dict, pricing: dict[str, tuple[float, float]]) -> float:
    p, c = pricing[row["model"]]
    return row["prompt_tokens"] * p / 1e6 + row["completion_tokens"] * c / 1e6


def summarize(rows: list[dict], pricing: dict) -> dict:
    """Core per-mode aggregate for an arbitrary row subset."""
    n = len(rows)
    return {
        "n": n,
        "answer_pct": _pct_true([r["correct_answer"] for r in rows]),
        "tool_pct": _pct_true([r["correct_tool"] for r in rows]),
        "tool_pct_attempted": _pct_true([r["correct_tool"] for r in rows if r["n_tool_calls"] > 0]),
        "zero_tool_pct": 100 * sum(1 for r in rows if r["n_tool_calls"] == 0) / n
        if n
        else float("nan"),
        "mean_prompt_tokens": _mean([r["prompt_tokens"] for r in rows]),
        "mean_completion_tokens": _mean([r["completion_tokens"] for r in rows]),
        "mean_total_tokens": _mean([r["total_tokens"] for r in rows]),
        "mean_turns": _mean([r["n_llm_turns"] for r in rows]),
        "mean_cost_usd": _mean([dollar_cost(r, pricing) for r in rows]),
    }


def by_mode(rows: list[dict], pricing: dict) -> dict:
    """Per-mode summary plus token/cost savings vs full."""
    out = {}
    full = summarize([r for r in rows if r["mode"] == "full"], pricing)
    for mode in MODES:
        s = summarize([r for r in rows if r["mode"] == mode], pricing)
        s["token_save_pct_vs_full"] = (
            100 * (1 - s["mean_total_tokens"] / full["mean_total_tokens"])
            if full["mean_total_tokens"]
            else float("nan")
        )
        s["cost_save_pct_vs_full"] = (
            100 * (1 - s["mean_cost_usd"] / full["mean_cost_usd"])
            if full["mean_cost_usd"]
            else float("nan")
        )
        out[mode] = s
    return out


def build_analysis(rows: list[dict], pricing: dict, exclude_broken: bool) -> dict:
    if exclude_broken:
        rows = [r for r in rows if not (r["mode"] == "toggle" and r["model"] in BROKEN_TOGGLE)]

    anth = [r for r in rows if is_anthropic(r["model"])]
    non_anth = [r for r in rows if not is_anthropic(r["model"])]
    models = sorted({r["model"] for r in rows})

    # Per-model x mode answer% / tool% / tokens
    per_model = {}
    for m in models:
        mr = [r for r in rows if r["model"] == m]
        per_model[m] = {
            "is_anthropic": is_anthropic(m),
            "modes": {
                mode: summarize([r for r in mr if r["mode"] == mode], pricing) for mode in MODES
            },
        }

    # Toggle-all behavior (toggle mode only)
    toggle_rows = [r for r in rows if r["mode"] == "toggle"]
    toggle_all = {
        "overall_toggled_all_pct": 100
        * sum(r["toggled_all"] for r in toggle_rows)
        / len(toggle_rows),
        "overall_mean_toggle_calls": _mean([r["n_toggle_calls"] for r in toggle_rows]),
        "per_model": {
            m: {
                "toggled_all_pct": 100
                * sum(r["toggled_all"] for r in [x for x in toggle_rows if x["model"] == m])
                / max(1, len([x for x in toggle_rows if x["model"] == m])),
                "mean_toggle_calls": _mean(
                    [r["n_toggle_calls"] for r in toggle_rows if r["model"] == m]
                ),
            }
            for m in sorted({r["model"] for r in toggle_rows})
        },
    }

    # Single vs multi-step accuracy by mode
    single_multi = {}
    for mode in MODES:
        mr = [r for r in rows if r["mode"] == mode]
        single_multi[mode] = {
            "single_answer_pct": _pct_true(
                [r["correct_answer"] for r in mr if r["task_id"] not in MULTI_STEP]
            ),
            "multi_answer_pct": _pct_true(
                [r["correct_answer"] for r in mr if r["task_id"] in MULTI_STEP]
            ),
        }

    # Outcome mix + act max-turns by model
    outcome_mix = {}
    for mode in MODES:
        mr = [r for r in rows if r["mode"] == mode]
        counts: dict[str, int] = {}
        for r in mr:
            counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
        outcome_mix[mode] = counts
    act_max_turns = {}
    for r in rows:
        if r["mode"] == "act" and r["outcome"] == "max_turns":
            act_max_turns[r["model"]] = act_max_turns.get(r["model"], 0) + 1

    return {
        "meta": {
            "n_rows": len(rows),
            "n_models": len(models),
            "models": models,
            "exclude_broken_toggle": exclude_broken,
            "broken_toggle_models": sorted(BROKEN_TOGGLE),
            "multi_step_tasks": sorted(MULTI_STEP),
        },
        "overall_by_mode": by_mode(rows, pricing),
        "non_anthropic_by_mode": by_mode(non_anth, pricing),  # HEADLINE
        "anthropic_by_mode": by_mode(anth, pricing),
        "per_model": per_model,
        "toggle_all": toggle_all,
        "single_vs_multi": single_multi,
        "outcome_mix": outcome_mix,
        "act_max_turns_by_model": dict(sorted(act_max_turns.items(), key=lambda kv: -kv[1])),
    }


# ── Markdown rendering ────────────────────────────────────────────────────────


def _mode_table(title: str, bm: dict) -> str:
    lines = [
        f"### {title}",
        "",
        "| Mode | N | Answer % | Tool % | Tool % (attempted) | Zero-tool % | Prompt tok | Total tok | Token save | $/run | $ save |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for mode in MODES:
        s = bm[mode]
        lines.append(
            f"| {mode} | {s['n']} | {s['answer_pct']:.1f} | {s['tool_pct']:.1f} | "
            f"{s['tool_pct_attempted']:.1f} | {s['zero_tool_pct']:.1f} | "
            f"{s['mean_prompt_tokens']:.0f} | {s['mean_total_tokens']:.0f} | "
            f"{s['token_save_pct_vs_full']:.1f}% | ${s['mean_cost_usd']:.5f} | "
            f"{s['cost_save_pct_vs_full']:.1f}% |"
        )
    return "\n".join(lines) + "\n"


def render_markdown(a: dict) -> str:
    out = ["# Gating Sweep — Computed Tables", ""]
    out.append(
        f"_Generated from {a['meta']['n_rows']} rows across {a['meta']['n_models']} models. "
        f"exclude_broken_toggle={a['meta']['exclude_broken_toggle']}._\n"
    )

    n_anth = sum(1 for m in a["per_model"].values() if m.get("is_anthropic"))
    n_total = len(a["per_model"])
    n_non = n_total - n_anth
    out.append(f"## Headline — Non-Anthropic models ({n_non})\n")
    out.append(_mode_table("Non-Anthropic by mode", a["non_anthropic_by_mode"]))
    out.append(f"## Anthropic models ({n_anth}) — reported separately\n")
    out.append(_mode_table("Anthropic by mode", a["anthropic_by_mode"]))
    out.append(f"## All {n_total} models\n")
    out.append(_mode_table("All models by mode", a["overall_by_mode"]))

    # Toggle-all
    out.append("## Toggle-all frequency (toggle mode)\n")
    out.append(
        f"Overall toggled-all: **{a['toggle_all']['overall_toggled_all_pct']:.1f}%**, "
        f"mean toggle calls **{a['toggle_all']['overall_mean_toggle_calls']:.2f}**.\n"
    )
    out.append("| Model | Toggled-all % | Mean toggle calls |")
    out.append("| --- | --- | --- |")
    for m, v in a["toggle_all"]["per_model"].items():
        out.append(f"| {m} | {v['toggled_all_pct']:.1f} | {v['mean_toggle_calls']:.2f} |")
    out.append("")

    # Single vs multi
    out.append("## Single vs multi-step answer accuracy\n")
    out.append("| Mode | Single-step % | Multi-step % |")
    out.append("| --- | --- | --- |")
    for mode in MODES:
        s = a["single_vs_multi"][mode]
        out.append(f"| {mode} | {s['single_answer_pct']:.1f} | {s['multi_answer_pct']:.1f} |")
    out.append("")

    # Per-model answer accuracy
    out.append("## Per-model answer accuracy by mode (* = Anthropic)\n")
    out.append("| Model | Full | Toggle | Act |")
    out.append("| --- | --- | --- | --- |")
    for m, pm in a["per_model"].items():
        star = "*" if pm["is_anthropic"] else ""
        f = pm["modes"]["full"]["answer_pct"]
        t = pm["modes"]["toggle"]["answer_pct"]
        ac = pm["modes"]["act"]["answer_pct"]
        out.append(f"| {star}{m} | {f:.1f} | {t:.1f} | {ac:.1f} |")
    out.append("")

    # Act looping
    out.append("## Act max-turns (looping) failures by model\n")
    out.append("| Model | Max-turns failures |")
    out.append("| --- | --- |")
    for m, n in a["act_max_turns_by_model"].items():
        out.append(f"| {m} | {n} |")
    out.append("")

    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/results.jsonl")
    ap.add_argument("--pricing", default="scripts/pricing.json")
    ap.add_argument("--out", default="results")
    ap.add_argument(
        "--exclude-broken",
        action="store_true",
        help="drop Llama-4-Maverick toggle rows (a model/harness incompat)",
    )
    args = ap.parse_args()

    rows = load_rows(Path(args.results))
    pricing = load_pricing(Path(args.pricing))
    missing = {r["model"] for r in rows} - set(pricing)
    if missing:
        raise SystemExit(f"Missing pricing for: {sorted(missing)}")

    analysis = build_analysis(rows, pricing, args.exclude_broken)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "analysis.json"
    md_path = out_dir / "analysis_tables.md"
    json_path.write_text(json.dumps(analysis, indent=2))
    md_path.write_text(render_markdown(analysis))

    h = analysis["non_anthropic_by_mode"]
    print(f"Wrote {json_path} and {md_path}")
    print("\nHEADLINE (non-Anthropic):")
    for mode in MODES:
        s = h[mode]
        print(
            f"  {mode:7} answer={s['answer_pct']:.1f}%  token_save={s['token_save_pct_vs_full']:.1f}%  "
            f"$save={s['cost_save_pct_vs_full']:.1f}%  zero_tool={s['zero_tool_pct']:.1f}%"
        )


if __name__ == "__main__":
    main()
