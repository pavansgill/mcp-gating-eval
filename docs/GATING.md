# The MCP Tool-Gating Convention

This document defines a lightweight convention for MCP server authors who want their server to be evaluable by **mcp-gating-eval** (and any compatible harness) under multiple tool-exposure modes.

---

## Why gating?

When an MCP server exposes many tools, sending every schema to the LLM on every call bloats the context window. The gating convention lets a server optionally hide its tools until the model requests them, enabling empirical measurement of:

- How many tokens each exposure strategy burns
- Whether hiding tools hurts or helps tool-selection accuracy
- Whether models defeat gating by requesting everything at once (`toggle all`)

---

## The two meta-tools

A server is "gated" if it exposes one or both of the following meta-tools. Both are optional and independent — a server may implement only one.

### `toggle`

Reveals or hides tools without letting the model call them directly.

**Convention name**: `toggle` (configurable in the harness via `toggle_tool:`)

**Required input schema**:
```json
{
  "type": "object",
  "properties": {
    "target": {
      "type": "string",
      "description": "Tool name, category name, or 'all'"
    },
    "on": {
      "type": "boolean",
      "description": "true to reveal, false to hide"
    }
  },
  "required": ["target", "on"]
}
```

**Behaviour contract**:
- `target: "all", on: true` MUST reveal every tool the server offers (not just a category). The harness relies on this to implement `full` mode.
- After a toggle call, the server SHOULD emit a `notifications/tools/list_changed` notification.
- `tools/list` after a toggle MUST reflect the new state.

**Enables**: `toggle` mode and `full` mode (harness calls `toggle all=true` at setup).

---

### `act`

A one-shot proxy that lets the model call any tool by name without the tool being listed in `tools/list`.

**Convention name**: `act` (configurable in the harness via `act_tool:`)

**Required input schema**:
```json
{
  "type": "object",
  "properties": {
    "tool": {
      "type": "string",
      "description": "Name of the tool to invoke"
    },
    "args": {
      "type": "object",
      "description": "Arguments to pass to the tool"
    }
  },
  "required": ["tool", "args"]
}
```

**Behaviour contract**:
- The server invokes the named tool with the given args and returns its result.
- The tool does NOT need to be visible in `tools/list` for `act` to call it.

**Enables**: `act` mode. In scoring, the harness records the inner `tool` argument as the tool actually called, not `"act"` itself.

---

## Guide resource (optional but recommended)

When using `toggle` or `act`, the LLM needs to know what tools exist and what they do — without seeing their schemas. Provide a guide resource:

- Expose it via the MCP `resources/list` endpoint.
- The harness discovers it automatically in this order:
  1. `guide_uri` set in `config.yaml` for the server
  2. If the server has exactly one resource → use it
  3. First resource whose `uri` or `name` contains `"guide"` (case-insensitive)
  4. None found → system prompt omits the catalog

The guide should be a human-readable catalog: tool names, one-line descriptions, and argument shapes. Markdown or plain text both work.

---

## Config overrides

If your server uses different names for the meta-tools, configure them in `config.yaml`:

```yaml
servers:
  - name: my-server
    binary: ./my-server
    toggle_tool: enable_tools   # default: "toggle"
    act_tool: invoke_tool       # default: "act"
    guide_uri: myscheme://docs  # default: auto-discover
```

---

## Example: just-calculate-mcp

[just-calculate-mcp](https://github.com/example/just-calculate-mcp) is the reference implementation. It exposes:
- 45 math tools, all hidden by default
- `toggle` — reveals/hides by tool name, category, or `"all"`
- `act` — proxies any math tool call without revealing it
- `calc://guide` — markdown catalog of all 45 tools with argument shapes

This makes it evaluable in all three modes (`full`, `toggle`, `act`) out of the box.

---

## Harness modes summary

| Mode | What the LLM sees | Requires |
|---|---|---|
| `full` | All tool schemas (after toggle-all at setup, or directly if no toggle) | Nothing (any MCP server) |
| `toggle` | Only the `toggle` tool + guide text; tool list grows as model reveals | `toggle` meta-tool |
| `act` | Only the `act` tool + guide text | `act` meta-tool |
