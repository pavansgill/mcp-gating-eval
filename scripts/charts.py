"""Render the findings charts from results/analysis.json.

This script does NO math. Every value it plots is read straight from analysis.json
(produced by analyze.py), so charts can never disagree with the tables. If a number
looks wrong, fix analyze.py, not here.

Usage:
  python scripts/analyze.py            # writes results/analysis.json first
  python scripts/charts.py             # writes results/charts/*.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODES = ["full", "toggle", "act"]
# Colorblind-safe (Wong) palette, one colour per mode.
MODE_COLOR = {"full": "#0072B2", "toggle": "#009E73", "act": "#D55E00"}


def _group_counts(a):
    """Count models per group from the data so legend labels can't drift."""
    pm = a["per_model"]
    n_anth = sum(1 for m in pm.values() if m.get("is_anthropic"))
    return len(pm) - n_anth, n_anth


def _bar_labels(ax, bars, fmt="{:.0f}"):
    for b in bars:
        h = b.get_height()
        if h != h:  # NaN
            continue
        ax.annotate(
            fmt.format(h),
            (b.get_x() + b.get_width() / 2, h),
            ha="center",
            va="bottom",
            fontsize=8,
            xytext=(0, 1),
            textcoords="offset points",
        )


def _save(fig, out_dir: Path, name: str):
    fig.tight_layout()
    path = out_dir / name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {path}")


def chart_token_cost(a, out_dir):
    """1. Mean total tokens by mode — non-Anthropic vs Anthropic (hatched)."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    n_non, n_anth = _group_counts(a)
    groups = [
        (f"Non-Anthropic ({n_non})", a["non_anthropic_by_mode"], ""),
        (f"Anthropic ({n_anth})", a["anthropic_by_mode"], "//"),
    ]
    width = 0.38
    xs = range(len(MODES))
    for gi, (label, bm, hatch) in enumerate(groups):
        vals = [bm[m]["mean_total_tokens"] for m in MODES]
        bars = ax.bar(
            [x + (gi - 0.5) * width for x in xs],
            vals,
            width,
            label=label,
            hatch=hatch,
            color=[MODE_COLOR[m] for m in MODES],
            edgecolor="black",
            linewidth=0.6,
        )
        _bar_labels(ax, bars)
    ax.set_xticks(list(xs))
    ax.set_xticklabels(MODES)
    ax.set_ylabel("Mean total tokens / run")
    ax.set_title("Context cost by mode (lower = cheaper)\nhatched = Anthropic")
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    _save(fig, out_dir, "01_token_cost_by_mode.png")


def chart_dollar_cost(a, out_dir):
    """2. Mean $/run by mode (non-Anthropic headline)."""
    fig, ax = plt.subplots(figsize=(6, 4))
    bm = a["non_anthropic_by_mode"]
    vals = [bm[m]["mean_cost_usd"] for m in MODES]
    saves = [bm[m]["cost_save_pct_vs_full"] for m in MODES]
    bars = ax.bar(MODES, vals, color=[MODE_COLOR[m] for m in MODES], edgecolor="black")
    for b, s in zip(bars, saves):
        ax.annotate(
            f"${b.get_height():.4f}\n(-{s:.0f}%)" if s > 0 else f"${b.get_height():.4f}",
            (b.get_x() + b.get_width() / 2, b.get_height()),
            ha="center",
            va="bottom",
            fontsize=8,
            xytext=(0, 1),
            textcoords="offset points",
        )
    ax.set_ylabel("Mean $ / run")
    ax.set_title("Dollar cost per task-run by mode (non-Anthropic)")
    _save(fig, out_dir, "02_dollar_cost_by_mode.png")


def chart_answer_accuracy(a, out_dir):
    """3. Answer accuracy by mode — non-Anthropic vs Anthropic."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    n_non, n_anth = _group_counts(a)
    groups = [
        (f"Non-Anthropic ({n_non})", a["non_anthropic_by_mode"], ""),
        (f"Anthropic ({n_anth})", a["anthropic_by_mode"], "//"),
    ]
    width = 0.38
    xs = range(len(MODES))
    for gi, (label, bm, hatch) in enumerate(groups):
        vals = [bm[m]["answer_pct"] for m in MODES]
        bars = ax.bar(
            [x + (gi - 0.5) * width for x in xs],
            vals,
            width,
            label=label,
            hatch=hatch,
            color=[MODE_COLOR[m] for m in MODES],
            edgecolor="black",
            linewidth=0.6,
        )
        _bar_labels(ax, bars, "{:.1f}")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(MODES)
    ax.set_ylim(60, 102)
    ax.set_ylabel("Correct answer %")
    ax.set_title(
        "Answer accuracy by mode\ntoggle preserves it; act degrades it (hatched = Anthropic)"
    )
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    _save(fig, out_dir, "03_answer_accuracy_by_mode.png")


def chart_confound(a, out_dir):
    """4. The zero-tool confound: zero-tool rate + raw vs attempted toggle tool%."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.2))
    bm = a["overall_by_mode"]
    z = [bm[m]["zero_tool_pct"] for m in MODES]
    bars = ax1.bar(MODES, z, color=[MODE_COLOR[m] for m in MODES], edgecolor="black")
    _bar_labels(ax1, bars, "{:.1f}")
    ax1.set_ylabel("% runs with zero tool calls")
    ax1.set_title("Hide-by-default makes models\nskip tools (all 18 models)")

    labels = ["full\nraw", "toggle\nraw", "toggle\nattempted-only"]
    vals = [bm["full"]["tool_pct"], bm["toggle"]["tool_pct"], bm["toggle"]["tool_pct_attempted"]]
    colors = [MODE_COLOR["full"], MODE_COLOR["toggle"], MODE_COLOR["toggle"]]
    bars = ax2.bar(labels, vals, color=colors, edgecolor="black")
    bars[2].set_alpha(0.55)
    _bar_labels(ax2, bars, "{:.1f}")
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("Correct tool %")
    ax2.set_title("Toggle's tool-selection 'drop' is mostly\nanswer-from-memory, not misrouting")
    _save(fig, out_dir, "04_zero_tool_confound.png")


def chart_toggle_all(a, out_dir):
    """5. Toggle-all frequency per model (Reddit critic)."""
    pm = a["toggle_all"]["per_model"]
    models = sorted(pm, key=lambda m: pm[m]["toggled_all_pct"], reverse=True)
    vals = [pm[m]["toggled_all_pct"] for m in models]
    colors = ["#CC79A7" if m.startswith("anthropic/") else "#56B4E9" for m in models]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh([m.split("/")[-1] for m in models], vals, color=colors, edgecolor="black")
    _overall = a["toggle_all"]["overall_toggled_all_pct"]
    ax.axvline(_overall, color="black", linestyle="--", linewidth=1)
    # Anchor the label to a mid-list row (Sonnet 4.6 if present) so it sits in the
    # whitespace beside the dashed line rather than crowding the top bar.
    try:
        _y = models.index("anthropic/claude-sonnet-4.6")
    except ValueError:
        _y = len(models) // 2
    ax.text(_overall + 0.3, _y, f"overall {_overall:.1f}%", fontsize=8, va="center", ha="left")
    ax.set_xlabel("% of toggle runs that revealed ALL tools")
    ax.set_title("Toggle-all abuse is rare\n(pink = Anthropic)")
    ax.invert_yaxis()
    _save(fig, out_dir, "05_toggle_all_frequency.png")


def chart_per_model_accuracy(a, out_dir):
    """6. Per-model answer accuracy across modes (grouped bars)."""
    pm = a["per_model"]
    models = sorted(pm, key=lambda m: (not pm[m]["is_anthropic"], m))
    fig, ax = plt.subplots(figsize=(12, 5))
    width = 0.27
    xs = range(len(models))
    for mi, mode in enumerate(MODES):
        vals = [pm[m]["modes"][mode]["answer_pct"] for m in models]
        ax.bar(
            [x + (mi - 1) * width for x in xs],
            vals,
            width,
            label=mode,
            color=MODE_COLOR[mode],
            edgecolor="black",
            linewidth=0.4,
        )
    ax.set_xticks(list(xs))
    ax.set_xticklabels(
        [("* " if pm[m]["is_anthropic"] else "") + m.split("/")[-1] for m in models],
        rotation=45,
        ha="right",
        fontsize=8,
    )
    ax.set_ylim(50, 102)
    ax.set_ylabel("Correct answer %")
    ax.set_title("Per-model answer accuracy by mode  (* = Anthropic)")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
    _save(fig, out_dir, "06_per_model_accuracy.png")


def chart_multistep(a, out_dir):
    """7. Act's multi-step degradation: single vs multi accuracy by mode."""
    sm = a["single_vs_multi"]
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    width = 0.38
    xs = range(len(MODES))
    single = [sm[m]["single_answer_pct"] for m in MODES]
    multi = [sm[m]["multi_answer_pct"] for m in MODES]
    b1 = ax.bar(
        [x - width / 2 for x in xs],
        single,
        width,
        label="single-step",
        color="#999999",
        edgecolor="black",
    )
    b2 = ax.bar(
        [x + width / 2 for x in xs],
        multi,
        width,
        label="multi-step",
        color="#E69F00",
        edgecolor="black",
    )
    _bar_labels(ax, b1, "{:.0f}")
    _bar_labels(ax, b2, "{:.0f}")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(MODES)
    ax.set_ylim(50, 102)
    ax.set_ylabel("Correct answer %")
    ax.set_title("Act degrades most on multi-step tasks")
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    _save(fig, out_dir, "07_multistep_degradation.png")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", default="results/analysis.json")
    ap.add_argument("--out", default="results/charts")
    args = ap.parse_args()

    a = json.loads(Path(args.analysis).read_text())
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Rendering charts:")
    chart_token_cost(a, out_dir)
    chart_dollar_cost(a, out_dir)
    chart_answer_accuracy(a, out_dir)
    chart_confound(a, out_dir)
    chart_toggle_all(a, out_dir)
    chart_per_model_accuracy(a, out_dir)
    chart_multistep(a, out_dir)
    print(f"Done — 7 charts in {out_dir}")


if __name__ == "__main__":
    main()
