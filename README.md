# mcp-gating-eval

[![CI](https://github.com/pavansgill/mcp-gating-eval/actions/workflows/ci.yml/badge.svg)](https://github.com/pavansgill/mcp-gating-eval/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

An evaluation harness for measuring how tool-exposure strategies affect LLM performance on MCP servers.

**Works with any MCP server.** Point it at a binary and a test suite and it tells you:

- How many tokens each exposure mode burns (full schemas vs gated access)
- Whether hiding tools hurts tool-selection accuracy
- How many LLM turns each mode takes
- Whether models defeat gating by requesting all tools at once

---

## The problem it measures

When an MCP server exposes many tools, every schema is sent to the LLM on every call — burning tokens proportional to the number of tools. Gated servers hide tools by default and let the model reveal only what it needs. But does this actually work? Does it hurt accuracy? Do models just toggle everything?

mcp-gating-eval runs the same task suite under multiple exposure modes and gives you a side-by-side comparison.

---

## Exposure modes

| Mode | LLM sees | Requires |
|---|---|---|
| `full` | All tool schemas | Any MCP server |
| `toggle` | One meta-tool that reveals/hides categories or individual tools | Server supports the [gating convention](docs/GATING.md) |
| `act` | One meta-tool that proxies any tool call without revealing schemas | Server supports the [gating convention](docs/GATING.md) |

Modes are **auto-detected** from the server's `tools/list` response — no config required.

---

## Quickstart

```bash
# 1. Clone and install
git clone https://github.com/pavansgill/mcp-gating-eval
cd mcp-gating-eval
python -m venv .venv && source .venv/bin/activate
pip install -e .

# 2. Set your API key (OpenRouter by default; see below for other providers)
export OPENROUTER_API_KEY=sk-or-...

# 3. Run against any MCP server
python -m src.runner \
  --tasks examples/minimal/tests.json \
  --mcp ./path/to/your-mcp-server \
  --models anthropic/claude-haiku-4-5 \
  --reps 1 --yes

# 4. Generate summary report
python -m src.report
```

Results land in `results/results.jsonl`. The report writes `results/summary.md` and `results/summary.csv`.

---

## Test suite format

The canonical format is JSON. Only `prompt` is required — omit any field and that metric is skipped (you still get token cost, latency, and tool-call data).

```json
[
  {
    "id": "scenario_natural",
    "prompt": "A sprinkler covers a circular patch of lawn with radius 5 m. How many square metres is that?",
    "expected_tools": ["area_2d"],
    "expected_answer": 78.5398,
    "tolerance": 0.001,
    "category": "geometry"
  },
  {
    "id": "baseline_explicit",
    "prompt": "Use the area_2d tool to find the area of a circle with radius 5.",
    "expected_tools": ["area_2d"],
    "expected_answer": 78.5398,
    "tolerance": 0.001,
    "category": "baseline"
  },
  {
    "id": "unscored_open_ended",
    "prompt": "Explain the difference between population variance and sample variance."
  }
]
```

Markdown (`.md`) and YAML (`.yaml`) task files are also accepted.

**Good practice**: write prompts as real-world scenarios. Don't name the tool in the prompt — that defeats the measurement. Use `category: baseline` for explicit-instruction cases to keep them separate in the report.

---

## CLI reference

```
python -m src.runner [options]

  --config path              Config file (default: config.yaml)
  --tasks path               Task suite (.json, .jsonl, .md, or .yaml)
  --mcp binary [args...]     Ad-hoc MCP server (replaces servers: in config)
  --models m1 m2 ...         Models to test (OpenRouter IDs or local model names)
  --modes full toggle act    Override modes (default: auto-detect)
  --tasks-filter id ...      Run a subset of tasks by id
  --reps N                   Override repetition count
  --base-url URL             LLM API base URL (default: https://openrouter.ai/api/v1)
  --api-key-env VAR          Env var holding the API key (default: OPENROUTER_API_KEY)
  --debug                    Save full message transcripts to results/transcripts/
  --resume                   Skip run_ids already in results.jsonl
  --yes                      Skip confirmation prompt
```

---

## Using other LLM providers

The harness uses the OpenAI chat-completions format, which is supported by OpenRouter, OpenAI, Together, Groq, Ollama, LM Studio, and vLLM.

```bash
# OpenAI
export OPENAI_API_KEY=sk-...
python -m src.runner --tasks tests.json --mcp ./server \
  --base-url https://api.openai.com/v1 --api-key-env OPENAI_API_KEY \
  --models gpt-4o-mini

# Local Ollama
python -m src.runner --tasks tests.json --mcp ./server \
  --base-url http://localhost:11434/v1 --api-key-env OLLAMA_KEY \
  --models llama3.1
```

Or set these in `config.yaml`:
```yaml
provider:
  base_url: https://openrouter.ai/api/v1
  api_key_env: OPENROUTER_API_KEY
```

---

## config.yaml

```yaml
provider:
  base_url: https://openrouter.ai/api/v1
  api_key_env: OPENROUTER_API_KEY

servers:
  - name: just-calculate-mcp
    binary: ../just-calculate-mcp/target/release/just-calculate-mcp
    # Optional overrides:
    # modes: [full, toggle, act]   # default: auto-detect
    # toggle_tool: toggle          # default: "toggle"
    # act_tool: act                # default: "act"
    # guide_uri: calc://guide      # default: auto-discover
    # system_prompt: ""            # appended to mode's default prompt

models:
  - anthropic/claude-haiku-4-5
  - anthropic/claude-sonnet-4-6
  - openai/gpt-4o-mini
  - google/gemini-2.0-flash-001

tasks_file: examples/calculator/tests.json
repetitions: 3
max_turns: 10
max_tool_calls: 25
results_dir: results
```

---

## Output

**`results/results.jsonl`** — one JSON line per run, flushed immediately (crash-safe):

| Field | Description |
|---|---|
| `model`, `mode`, `server`, `task_id`, `rep` | Run identity |
| `outcome` | `ok` / `wrong_answer` / `wrong_tool` / `max_turns` / `error` |
| `tools_called` | Ordered list of tools the model called |
| `correct_tool` | Bool (null if no ground truth in suite) |
| `correct_answer` | Bool (null if no ground truth) |
| `prompt_tokens`, `completion_tokens`, `total_tokens` | Per-run token cost |
| `n_llm_turns`, `n_tool_calls`, `wall_time_s` | Latency metrics |
| `n_toggle_calls`, `toggled_all`, `toggle_targets` | Toggle-abuse metrics |
| `final_answer_text` | The model's final text response |

**`results/summary.md`** — 5 tables: accuracy, token cost, latency, toggle behavior, failure breakdown.

**`results/summary.csv`** — per-(model, mode) aggregates for charting.

---

## Making your MCP server evaluable in toggle/act modes

See [GATING.md](docs/GATING.md) for the convention. TL;DR: expose a tool named `toggle` that accepts `{"target": "all"|name, "on": bool}` and a tool named `act` that accepts `{"tool": name, "args": {...}}`. The harness detects them automatically.

---

## Reproducing the published results

The raw run logs from the sweep behind the write-up live in
[docs/audit/](docs/audit/), and the analysis is fully scripted — no number is
hand-entered. To recompute everything yourself:

```bash
python scripts/analyze.py --results docs/audit/sweep-final-5346runs.jsonl
python scripts/charts.py        # regenerates the data charts
python scripts/diagrams.py      # regenerates the concept diagrams
```

See [docs/audit/README.md](docs/audit/README.md) for what each log contains.

---

## Development

```bash
pip install -e ".[dev]"
pytest                     # offline tests (no binary, no API key needed)
pytest tests/test_mcp_client.py  # live smoke tests (requires jcm binary)
```

---

## License

Apache-2.0 — see [LICENSE](LICENSE).
