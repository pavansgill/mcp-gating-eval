# SPEC: mcp-gating-eval — an evaluation harness for MCP tool-exposure strategies

## Purpose

Build a Python repo that empirically answers four questions about
`just-calculate-mcp` (a Rust MCP server with 45 math tools behind a
toggle/act gating layer):

1. **Tool-selection accuracy** — does hiding tools behind gating hurt the
   model's ability to pick the right tool, compared to exposing all 45 schemas?
2. **Context cost** — how many prompt tokens does each exposure mode actually
   burn per task?
3. **Latency / round-trips** — how many LLM turns does each mode take to
   complete a task (toggle pays an extra reveal call; act doesn't)?
4. **Toggle-all behavior** — when given the `toggle` tool, do models just
   reveal everything ("toggle all") to see the full picture, defeating the
   purpose? Measure how often, per model.

The harness runs the same task suite against multiple models via the
**OpenRouter API** under three exposure modes, repeats each run N times, and
emits a results JSONL plus a summary markdown report.

## Non-goals (v1)

- Do NOT build a generic "evaluate any MCP server" framework. Hard-code
  against just-calculate-mcp's surface, but keep the MCP client module
  generic so it can be reused later.
- No web UI, no database. Files only.
- No streaming. Plain request/response.

---

## Repo layout

```
mcp-gating-eval/
├── README.md
├── pyproject.toml          # deps: httpx, pyyaml, tiktoken (optional), rich
├── config.yaml             # models, modes, repetitions, paths, limits
├── tasks.yaml              # the task suite (see below)
├── src/
│   ├── mcp_client.py       # stdio JSON-RPC MCP client (subprocess)
│   ├── llm.py              # OpenRouter chat-completions wrapper
│   ├── modes.py            # the three exposure-mode strategies
│   ├── runner.py           # orchestrates task × model × mode × rep
│   ├── metrics.py          # scoring + aggregation
│   └── report.py           # results.jsonl → summary.md tables
└── results/                # gitignored except .gitkeep
```

Python 3.11+. Use `httpx` for HTTP. Use only stdlib `asyncio` +
`subprocess` for the MCP client. Keep modules small and testable.

---

## Component 1: `mcp_client.py` — stdio MCP client

The Rust server speaks **JSON-RPC 2.0 over stdio, newline-delimited**
(one JSON object per line). Implement a minimal client:

- `MCPClient(binary_path: str)` — spawns the server as a subprocess with
  pipes. One fresh subprocess **per task run** (state must not leak between
  runs — toggled tools persist within a session, which is intended *within*
  a task but must reset *between* tasks).
- `initialize()` — send the `initialize` request
  (protocolVersion "2024-11-05", empty capabilities, clientInfo), then the
  `notifications/initialized` notification.
- `list_tools() -> list[dict]` — `tools/list`, returns tool schemas.
- `call_tool(name: str, arguments: dict) -> str` — `tools/call`, return the
  concatenated text content. If the response is a JSON-RPC error, return a
  string like `ERROR: <message>` (the model should see errors, not crash
  the harness).
- `read_resource(uri: str) -> str` — `resources/read` for `calc://guide`.
- **Handle notifications:** the server emits
  `notifications/tools/list_changed` after a toggle. Notifications have no
  `id` — when reading lines, route messages without an `id` to a
  notification handler (just set a `tools_dirty` flag) and keep waiting for
  the actual response. Never treat a notification as a response.
- Match responses to requests by `id` (monotonic int counter). A simple
  read-loop that buffers by id is fine; full async multiplexing is not
  required since calls are sequential.
- `close()` — terminate the subprocess. Use context-manager support.
- Timeout every request at 15s; on timeout, kill the subprocess and raise.

Smoke test to verify framing before building anything else:
```
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}\n' | ./just-calculate-mcp
```

## Component 2: `llm.py` — OpenRouter wrapper

- POST `https://openrouter.ai/api/v1/chat/completions` with
  `Authorization: Bearer $OPENROUTER_API_KEY`.
- OpenAI-format payload: `model`, `messages`, `tools` (list of
  `{"type":"function","function":{...}}`), `tool_choice: "auto"`,
  `temperature: 0`.
- Convert MCP tool schemas → OpenAI function schemas:
  `{"type": "function", "function": {"name": tool["name"], "description":
  tool.get("description",""), "parameters": tool.get("inputSchema", {})}}`.
- Return the full response object; the runner needs `usage`
  (prompt_tokens, completion_tokens) from every call, and the message
  (content and/or tool_calls).
- Retry 429/5xx with exponential backoff (3 attempts). Surface the
  `x-deny-reason`/error body in the exception message for debugging.
- Respect a per-call hard timeout of 120s.

## Component 3: `modes.py` — the three exposure strategies

Each mode defines: (a) which tools are sent to the LLM, (b) the system
prompt, (c) how a model tool-call is executed against the MCP server.

### Mode `full` (baseline)
- At session start, call `toggle {"target":"all","on":true}` via the MCP
  client so `tools/list` returns everything, then send **all ~45 schemas**
  (exclude `toggle` and `act` themselves from the LLM-facing list) to the
  model.
- System prompt: "You are a precise assistant with access to calculator
  tools. Use them to answer. Give the final numeric answer."
- Tool calls map 1:1 to MCP `tools/call`.

### Mode `toggle`
- LLM sees only the `toggle` tool schema, plus the contents of
  `calc://guide` embedded in the system prompt (read it once via
  `read_resource`).
- After every `toggle` call, re-run `tools/list` and rebuild the
  LLM-facing tool list from whatever is now visible (always keep `toggle`
  in the list; never expose `act` in this mode — filter it out).
- System prompt: guide text + "Tools are hidden by default. Use `toggle`
  to reveal the category or tool you need, call it, then answer. Reveal
  only what you need."
- **Instrumentation:** record every toggle call's `target`. A run counts
  as `toggled_all = true` if any call used `target: "all"`. Also record
  `n_toggle_calls` and the set of targets.

### Mode `act`
- LLM sees only the `act` tool schema, plus `calc://guide` in the system
  prompt.
- All work goes through `act {"tool": ..., "args": {...}}` → MCP
  `tools/call` on `act`.
- System prompt: guide text + "Call any calculator tool through `act`.
  The guide above documents every tool and its argument shape."

### Shared agent loop (in `runner.py`)
1. Send messages + tools to the LLM.
2. If the response contains tool_calls: execute each against the MCP
   server (per the mode), append the assistant message and `role:"tool"`
   results, go to 1.
3. If plain content: that's the final answer.
4. Hard caps: max 10 LLM turns per task, max 25 tool executions. Exceeding
   a cap marks the run `outcome: "max_turns"`.
5. Accumulate `usage` across all LLM calls in the run.

## Component 4: `tasks.yaml` — task suite

~24 tasks. Each task:

```yaml
- id: geo_circle_area
  prompt: "What is the area of a circle with radius 5? Give a number."
  expected_tools: [area_2d]      # any of these counts as correct selection
  expected_answer: 78.5398
  tolerance: 0.001               # relative tolerance
  category: geometry
  multi_step: false
```

Coverage requirements:
- At least one task in each of ~12 distinct categories (arithmetic, powers,
  trig, statistics, combinatorics, number_theory, finance, geometry,
  programmer/base-convert, unit_convert, linear_algebra, probability).
- 4–6 **multi-step tasks** that require 2–3 different tools, ideally
  crossing categories (e.g., "compute the area of a circle of radius 3,
  then express that value in hexadecimal" → area_2d + base_convert;
  "mean of [2,4,6,8], then that many choose 2" → descriptive_stats +
  combinatorics). Multi-step tasks are where gating modes differ most.
- 2–3 **distractor tasks** with phrasing that plausibly matches multiple
  tools ("how far apart are the points (0,0) and (3,4)?" — distance_2d,
  not vector_ops) to probe selection accuracy.
- Word the prompts naturally; do NOT name the tool in the prompt.
- Every expected_answer must be verified by actually computing it (the
  builder should compute each value in Python while writing the file).

Answer extraction: parse the final assistant message for the last number
(regex over floats, handle scientific notation and commas). If
`expected_answer` is a string (e.g., hex "0x1C"), do a normalized
substring match instead.

## Component 5: `runner.py`, `config.yaml`

`config.yaml`:
```yaml
server_binary: ../just-calculate-mcp/target/release/just-calculate-mcp
models:
  - anthropic/claude-haiku-4.5
  - anthropic/claude-sonnet-4.6
  - openai/gpt-4o-mini
  - google/gemini-2.0-flash-001
  - meta-llama/llama-3.3-70b-instruct
modes: [full, toggle, act]
repetitions: 3
max_turns: 10
results_dir: results
```
(Model IDs must be validated against OpenRouter's live model list at build
time — treat the list above as placeholders, and make it trivially
editable.)

Runner behavior:
- Iterate model × mode × task × rep. Fresh MCP subprocess per run.
- Write one JSON line per run to `results/results.jsonl`, flushed
  immediately (crash-safe). Fields:
  `run_id, model, mode, task_id, rep, outcome
  (ok|wrong_answer|wrong_tool|max_turns|error), tools_called (ordered
  list), correct_tool (bool), correct_answer (bool), n_llm_turns,
  n_tool_calls, n_toggle_calls, toggled_all (bool), toggle_targets,
  prompt_tokens, completion_tokens, total_tokens, wall_time_s,
  final_answer_text, error (nullable)`.
- `correct_tool` for multi-step tasks: all expected_tools appear in
  tools_called (order-insensitive). In `act` mode, the "tool called" is
  the inner `tool` argument of the act call, not "act".
- Support `--resume` (skip run_ids already present in the JSONL) and
  `--models/--modes/--tasks` CLI filters. Print progress with `rich`.
- Catch all per-run exceptions; record `outcome: "error"` and continue.
- Rough cost guard: print estimated total LLM calls before starting and
  require `--yes` or interactive confirm.

## Component 6: `report.py`

Read `results.jsonl`, emit `results/summary.md` with these tables
(rows = model, grouped by mode):

1. **Accuracy:** correct_answer %, correct_tool %, per mode.
2. **Cost:** mean prompt_tokens and total_tokens per task, per mode —
   this is the headline context-burn comparison.
3. **Latency proxy:** mean n_llm_turns and wall_time_s per mode.
4. **Toggle behavior:** % of toggle-mode runs with toggled_all=true,
   mean n_toggle_calls, per model.
5. **Failure breakdown:** outcome counts per mode.
6. A short auto-generated "headline numbers" paragraph at the top
   (e.g., "act mode used X% fewer prompt tokens than full at a Y-point
   accuracy difference").

Also emit `summary.csv` of the per-(model, mode) aggregates for charting.

## Build order & verification

1. `mcp_client.py` + a `tests/test_mcp_client.py` that spawns the real
   binary and asserts: initialize works, default tools/list has exactly
   2 tools, toggle reveals geometry (list grows), act computes circle
   area = 78.5398…, guide resource is non-empty. **Do not proceed until
   these pass.**
2. `llm.py` with one live smoke call (cheapest model) gated behind
   `OPENROUTER_API_KEY` being set.
3. `modes.py` + agent loop; run ONE task, one model, all three modes,
   and eyeball the transcripts (add a `--debug` flag that dumps full
   message logs to `results/transcripts/`).
4. Full `tasks.yaml` with verified answers.
5. Full runner + report. Do a mini-run (1 model, 1 rep) before the full
   matrix.

## Pitfalls to avoid

- Tool schemas from MCP use `inputSchema`; OpenAI format wants
  `parameters`. Some models reject schemas with unsupported JSON-Schema
  keywords — strip `$schema` keys if present.
- OpenRouter tool_call arguments arrive as a JSON **string**; parse it.
  Handle malformed JSON from weaker models: record as a failed tool call
  with an error message fed back to the model, don't crash.
- The toggle-mode tool list is dynamic — rebuild it from `tools/list`
  after every toggle, or the model will call tools the API doesn't know.
- Temperature 0 everywhere; record the OpenRouter `model` string actually
  used from the response (routing can substitute variants).
- Don't trust `usage` to exist on every provider response — default to 0
  and flag the run.
