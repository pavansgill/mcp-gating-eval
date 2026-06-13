# Audit data

The raw run logs from the gating sweep, published so anyone can recompute the numbers
in the README and the write-up themselves. Nothing in the findings is hand-entered —
every figure comes out of `scripts/analyze.py` reading these files.

Each line is one run: its inputs, the tools the model called, token counts, and the
outcome. There are **no timestamps and no account identifiers** in these records (see the
field list in the [main README](../../README.md#output)). The only time-like field is
`wall_time_s`, a per-run duration.

## Files

| File | Runs | Errored | What it is |
|---|---|---|---|
| `sweep-final-5346runs.jsonl` | 5,346 | 0 | The clean dataset. **Every published figure is computed from this file.** 18 models x 33 tasks x 3 modes x 3 reps. |
| `sweep-pre-repair-345errored.jsonl` | 5,346 | 345 | The same sweep *before* the mid-run OpenRouter credit top-up. 345 runs errored at the credit wall and were re-run; included for transparency so you can see exactly what the repair fixed. Not used for any published number. |

## Reproduce the numbers

```bash
pip install -e .

# Recompute every aggregate from the raw runs
python scripts/analyze.py --results docs/audit/sweep-final-5346runs.jsonl
# -> writes results/analysis.json (the single source of truth for the charts)

# Regenerate the data charts and the concept diagrams
python scripts/charts.py
python scripts/diagrams.py
# -> writes results/charts/*.png
```

If a number in the write-up looks wrong, the file that produced it and the script that
computed it are both here. That is the point.
