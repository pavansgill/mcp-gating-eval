"""Render the *concept* diagrams for the write-up (not data charts).

Unlike charts.py, these explain the mechanism rather than plot results, so they
contain hard-coded layout only — no numbers that could drift from analysis.json.
The two figures quoted in the prose (16.5%, 87.3% vs 93.0%) are labels, and they
match FINDINGS.md / analysis.json by hand; if those change, update the strings here.

Palette is shared with charts.py (Wong colorblind-safe) so the diagrams and the
data charts read as one set.

Usage:
  python scripts/diagrams.py            # writes results/charts/00_modes.png etc.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

# Shared with charts.py
MODE_COLOR = {"full": "#0072B2", "toggle": "#009E73", "act": "#D55E00"}
INK = "#222222"
MUTED = "#666666"


def _box(ax, x, y, w, h, text, *, fc="white", ec=INK, tc=INK, fs=10, bold=False, lw=1.2):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.06",
            linewidth=lw,
            edgecolor=ec,
            facecolor=fc,
            mutation_aspect=1,
        )
    )
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=fs,
        color=tc,
        weight="bold" if bold else "normal",
    )


def _arrow(
    ax,
    x0,
    y0,
    x1,
    y1,
    *,
    color=INK,
    lw=1.6,
    style="-|>",
    label=None,
    lfs=8,
    lcolor=MUTED,
    rad=0.0,
    ldy=0.06,
):
    ax.add_patch(
        FancyArrowPatch(
            (x0, y0),
            (x1, y1),
            arrowstyle=style,
            mutation_scale=14,
            linewidth=lw,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
        )
    )
    if label:
        ax.text(
            (x0 + x1) / 2,
            (y0 + y1) / 2 + ldy,
            label,
            ha="center",
            va="bottom",
            fontsize=lfs,
            color=lcolor,
        )


def _frame(ax):
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")


def _save(fig, out_dir: Path, name: str):
    path = out_dir / name
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  wrote {path}")


# ---------------------------------------------------------------------------
# Diagram A — "What the model sees" across the three modes
# ---------------------------------------------------------------------------
def diagram_modes(out_dir: Path):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.6))
    fig.suptitle("What the model sees in each mode", fontsize=14, weight="bold", y=1.02)

    # full -------------------------------------------------------------
    ax = axes[0]
    _frame(ax)
    ax.text(0.5, 0.95, "full", ha="center", fontsize=13, weight="bold", color=MODE_COLOR["full"])
    ax.text(0.5, 0.88, "the MCP default", ha="center", fontsize=9, color=MUTED)
    for i in range(7):
        y = 0.74 - i * 0.085
        faded = i >= 5
        _box(
            ax,
            0.16,
            y,
            0.68,
            0.062,
            "…" if faded else f"tool_{i + 1}  schema",
            fc=MODE_COLOR["full"] if not faded else "white",
            ec=MODE_COLOR["full"],
            tc="white" if not faded else MUTED,
            fs=9,
            lw=1.0,
        )
    ax.text(
        0.5, 0.06, "all 45 schemas in context,\nevery call", ha="center", fontsize=9.5, color=INK
    )

    # toggle -----------------------------------------------------------
    ax = axes[1]
    _frame(ax)
    ax.text(
        0.5, 0.95, "toggle", ha="center", fontsize=13, weight="bold", color=MODE_COLOR["toggle"]
    )
    ax.text(0.5, 0.88, "hide, then reveal on demand", ha="center", fontsize=9, color=MUTED)
    _box(
        ax,
        0.18,
        0.76,
        0.30,
        0.08,
        "toggle",
        fc=MODE_COLOR["toggle"],
        ec=MODE_COLOR["toggle"],
        tc="white",
        fs=10,
        bold=True,
    )
    _box(ax, 0.52, 0.76, 0.30, 0.08, "guide", fc="white", ec=MODE_COLOR["toggle"], tc=INK, fs=10)
    ax.text(0.5, 0.685, "toggle(geometry, on)", ha="center", va="center", fontsize=8.5, color=MUTED)
    _arrow(ax, 0.5, 0.63, 0.5, 0.50, color=MODE_COLOR["toggle"])
    for i in range(3):
        _box(
            ax,
            0.20 + i * 0.21,
            0.36,
            0.18,
            0.07,
            f"geo_{i + 1}",
            fc="white",
            ec=MODE_COLOR["toggle"],
            tc=INK,
            fs=8.5,
        )
    ax.text(0.5, 0.27, "+3 more", ha="center", fontsize=8, color=MUTED)
    ax.text(
        0.5,
        0.06,
        "2 tools + guide;\nreal schemas load lazily",
        ha="center",
        fontsize=9.5,
        color=INK,
    )

    # act --------------------------------------------------------------
    ax = axes[2]
    _frame(ax)
    ax.text(0.5, 0.95, "act", ha="center", fontsize=13, weight="bold", color=MODE_COLOR["act"])
    ax.text(0.5, 0.88, "proxy every call", ha="center", fontsize=9, color=MUTED)
    _box(
        ax,
        0.18,
        0.76,
        0.30,
        0.08,
        "act",
        fc=MODE_COLOR["act"],
        ec=MODE_COLOR["act"],
        tc="white",
        fs=10,
        bold=True,
    )
    _box(ax, 0.52, 0.76, 0.30, 0.08, "guide", fc="white", ec=MODE_COLOR["act"], tc=INK, fs=10)
    ax.text(0.5, 0.685, "act{tool, args}", ha="center", va="center", fontsize=8.5, color=MUTED)
    _arrow(ax, 0.5, 0.63, 0.5, 0.50, color=MODE_COLOR["act"])
    _box(ax, 0.30, 0.36, 0.40, 0.09, "→ result", fc="#fbeee6", ec=MODE_COLOR["act"], tc=INK, fs=10)
    ax.text(
        0.5, 0.06, "1 tool + guide;\nno tool schemas, ever", ha="center", fontsize=9.5, color=INK
    )

    _save(fig, out_dir, "00_modes.png")


# ---------------------------------------------------------------------------
# Diagram B — the round-trip difference (toggle vs act)
# ---------------------------------------------------------------------------
def diagram_flow(out_dir: Path):
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.2))
    fig.suptitle("Why toggle costs a round-trip and act doesn't", fontsize=14, weight="bold", y=1.0)

    def lane(ax, color, steps, note):
        _frame(ax)
        n = len(steps)
        bw, gap = 0.155, (1 - 0.04 - n * 0.155) / (n - 1)
        x = 0.02
        centers = []
        for i, (label, kind) in enumerate(steps):
            fc = color if kind == "act" else "white"
            tc = "white" if kind == "act" else INK
            _box(ax, x, 0.42, bw, 0.30, label, fc=fc, ec=color, tc=tc, fs=8.6, bold=(kind == "act"))
            centers.append(x + bw / 2)
            x += bw + gap
        for i in range(n - 1):
            _arrow(
                ax,
                centers[i] + bw / 2 - 0.005,
                0.57,
                centers[i + 1] - bw / 2 + 0.005,
                0.57,
                color=color,
                lw=1.6,
                ldy=0.0,
            )
        ax.text(0.5, 0.12, note, ha="center", fontsize=10.5, color=color, weight="bold")

    lane(
        axes[0],
        MODE_COLOR["toggle"],
        [
            ("Model", "n"),
            ("toggle\n(reveal)", "act"),
            ("Server\nreveals 6 tools", "n"),
            ("Model\ncalls area_2d", "n"),
            ("Server\nruns it", "n"),
            ("Answer", "n"),
        ],
        "toggle: 2 server round-trips before the answer",
    )

    lane(
        axes[1],
        MODE_COLOR["act"],
        [
            ("Model", "n"),
            ("act{tool,\nargs}", "act"),
            ("Server\nruns it", "n"),
            ("Answer", "n"),
        ],
        "act: 1 round-trip, no reveal step",
    )

    _save(fig, out_dir, "00b_flow.png")


# ---------------------------------------------------------------------------
# Diagram C — the confound: "no tool" gets scored as "wrong tool"
# ---------------------------------------------------------------------------
def diagram_confound(out_dir: Path):
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    _frame(ax)
    ax.set_title(
        "Why raw tool-selection looks worse than it is (toggle mode)", fontsize=13.5, weight="bold"
    )

    _box(
        ax,
        0.30,
        0.86,
        0.40,
        0.09,
        "every toggle run is scored…",
        fc="#f2f2f2",
        ec=INK,
        tc=INK,
        fs=10.5,
        bold=True,
    )

    # correct branch
    _arrow(ax, 0.45, 0.85, 0.24, 0.70, color=MUTED, rad=0.1)
    _box(
        ax,
        0.06,
        0.56,
        0.34,
        0.13,
        "called the RIGHT tool\n= correct",
        fc="#e3f3ee",
        ec=MODE_COLOR["toggle"],
        tc=INK,
        fs=10,
    )

    # wrong branch
    _arrow(ax, 0.55, 0.85, 0.74, 0.70, color=MUTED, rad=-0.1)
    _box(
        ax,
        0.58,
        0.62,
        0.36,
        0.075,
        "scored 'wrong tool'",
        fc="#fbeee6",
        ec=MODE_COLOR["act"],
        tc=INK,
        fs=10,
        bold=True,
    )

    _box(
        ax,
        0.50,
        0.40,
        0.20,
        0.13,
        "called the\nWRONG tool\n(real miss)",
        fc="white",
        ec=MODE_COLOR["act"],
        tc=INK,
        fs=9,
    )
    _box(
        ax,
        0.74,
        0.40,
        0.22,
        0.13,
        "called NO tool\n(answered from\nmemory)",
        fc="#fdf0c9",
        ec="#caa204",
        tc=INK,
        fs=9,
        lw=1.6,
    )
    _arrow(ax, 0.66, 0.61, 0.60, 0.535, color=MODE_COLOR["act"], rad=0.0)
    _arrow(ax, 0.80, 0.61, 0.85, 0.535, color="#caa204", rad=0.0)

    # Caption sits directly under the highlighted 'no tool' box, no crossing arrow.
    ax.text(
        0.85,
        0.37,
        "16.5% of toggle runs\n(2.1% under full).\nThe model picked no tool at all,\n"
        "so counting it as 'wrong tool'\nis the confound.",
        ha="center",
        va="top",
        fontsize=9,
        color="#8a6d00",
    )

    ax.text(
        0.06,
        0.21,
        "Look only at the runs that\nactually tried a tool:\ntoggle 87.3% vs full 93.0%.",
        ha="left",
        va="center",
        fontsize=10.5,
        color=INK,
        bbox=dict(boxstyle="round,pad=0.5", fc="#eef4fb", ec=MODE_COLOR["full"]),
    )

    _save(fig, out_dir, "04b_confound_concept.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/charts", help="output directory")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Rendering concept diagrams to {out_dir}/ …")
    diagram_modes(out_dir)
    diagram_flow(out_dir)
    diagram_confound(out_dir)
    print("done.")


if __name__ == "__main__":
    main()
