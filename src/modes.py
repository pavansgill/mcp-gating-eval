"""Tool-exposure mode strategies for the evaluation harness.

Modes are MCP-agnostic. Server capabilities (which gating tools exist, what
guide text is available) are discovered at runtime via discover_capabilities().
See docs/GATING.md for the toggle/act convention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.mcp_client import MCPClient

_DEFAULT_SYSTEM = (
    "You are a helpful assistant. Use the provided tools to complete the task. "
    "State your final answer clearly."
)

# Appended to every mode's system prompt so answer extraction (metrics.py) can
# parse a deterministic sentinel instead of guessing at free-form prose.
_ANSWER_FORMAT = (
    "When you have the final result, end your reply with a line in exactly this form:\n"
    "ANSWER: <value>\n"
    "where <value> is just the number or requested value, with no units or extra words."
)


@dataclass
class ServerCaps:
    """Discovered capabilities of an MCP server."""

    toggle_tool: str | None = None  # name of the toggle meta-tool, if present
    act_tool: str | None = None  # name of the act meta-tool, if present
    guide_text: str | None = None  # catalog text from a guide resource, if found
    all_tools: list[dict] = field(default_factory=list)  # raw tools/list result


def discover_capabilities(client: "MCPClient", server_cfg: dict) -> ServerCaps:
    """Probe the server to determine gating capabilities and guide text.

    Uses config overrides (`toggle_tool`, `act_tool`, `guide_uri`) when
    provided; falls back to the convention names "toggle"/"act".
    """
    all_tools = client.list_tools()
    tool_names = {t["name"] for t in all_tools}

    toggle_name = server_cfg.get("toggle_tool", "toggle")
    act_name = server_cfg.get("act_tool", "act")

    toggle_tool = toggle_name if toggle_name in tool_names else None
    act_tool = act_name if act_name in tool_names else None

    guide_text = _discover_guide(client, server_cfg)

    return ServerCaps(
        toggle_tool=toggle_tool,
        act_tool=act_tool,
        guide_text=guide_text,
        all_tools=all_tools,
    )


def _discover_guide(client: "MCPClient", server_cfg: dict) -> str | None:
    """Find and read a guide resource using the priority order from docs/GATING.md."""
    # 1. Explicit config override
    if "guide_uri" in server_cfg:
        try:
            text = client.read_resource(server_cfg["guide_uri"])
            return text or None
        except Exception:
            return None

    try:
        resources = client.list_resources()
    except Exception:
        return None

    if not resources:
        return None

    # 2. Exactly one resource → use it
    if len(resources) == 1:
        target = resources[0]
    else:
        # 3. First resource whose uri or name contains "guide" (case-insensitive)
        target = next(
            (
                r
                for r in resources
                if "guide" in r.get("uri", "").lower() or "guide" in r.get("name", "").lower()
            ),
            None,
        )

    if target is None:
        return None

    try:
        text = client.read_resource(target["uri"])
        return text or None
    except Exception:
        return None


def auto_detect_modes(caps: ServerCaps) -> list[str]:
    """Return which modes are available given server caps."""
    modes = ["full"]
    if caps.toggle_tool:
        modes.append("toggle")
    if caps.act_tool:
        modes.append("act")
    return modes


# ── Instrumentation ────────────────────────────────────────────────────────────


@dataclass
class ModeInstrumentation:
    n_toggle_calls: int = 0
    toggled_all: bool = False
    toggle_targets: list[str] = field(default_factory=list)

    def record_toggle(self, target: str) -> None:
        self.n_toggle_calls += 1
        self.toggle_targets.append(target)
        if target == "all":
            self.toggled_all = True


# ── Mode strategies ────────────────────────────────────────────────────────────


class FullMode:
    """Expose all domain tools. If the server has a toggle meta-tool, call
    toggle(all=True) at setup to reveal hidden tools, then filter meta-tools
    from the LLM-facing list. Works for any MCP server."""

    name = "full"

    def setup(
        self, client: "MCPClient", caps: ServerCaps, extra_system: str = ""
    ) -> tuple[str, list[dict]]:
        if caps.toggle_tool:
            client.call_tool(caps.toggle_tool, {"target": "all", "on": True})
            tools = client.list_tools()
        else:
            tools = caps.all_tools

        meta = {caps.toggle_tool, caps.act_tool} - {None}
        llm_tools = [t for t in tools if t["name"] not in meta]

        system = _DEFAULT_SYSTEM
        if extra_system:
            system = f"{system}\n\n{extra_system}"
        return f"{system}\n\n{_ANSWER_FORMAT}", llm_tools

    def execute(
        self,
        client: "MCPClient",
        name: str,
        arguments: dict,
        llm_tools: list[dict],
        instr: ModeInstrumentation,
        caps: ServerCaps,
    ) -> tuple[str, str]:
        result = client.call_tool(name, arguments)
        return name, result

    def post_call_tools(
        self, client: "MCPClient", llm_tools: list[dict], caps: ServerCaps
    ) -> list[dict]:
        return llm_tools  # static


class ToggleMode:
    """LLM sees only the toggle tool + optional guide; rebuilds tool list after
    each call. Requires caps.toggle_tool to be set."""

    name = "toggle"

    def setup(
        self, client: "MCPClient", caps: ServerCaps, extra_system: str = ""
    ) -> tuple[str, list[dict]]:
        if not caps.toggle_tool:
            raise ValueError(
                "toggle mode requires the server to expose a 'toggle' tool (see docs/GATING.md)"
            )
        tools = client.list_tools()
        llm_tools = [t for t in tools if t["name"] == caps.toggle_tool]

        parts = []
        if caps.guide_text:
            parts.append(caps.guide_text)
        parts.append(
            f"Tools are hidden by default. Use `{caps.toggle_tool}` to reveal the "
            "category or tool you need, call it, then answer. Reveal only what you need."
        )
        if extra_system:
            parts.append(extra_system)
        parts.append(_ANSWER_FORMAT)
        return "\n\n".join(parts), llm_tools

    def execute(
        self,
        client: "MCPClient",
        name: str,
        arguments: dict,
        llm_tools: list[dict],
        instr: ModeInstrumentation,
        caps: ServerCaps,
    ) -> tuple[str, str]:
        if name == caps.toggle_tool:
            instr.record_toggle(str(arguments.get("target", "")))
        result = client.call_tool(name, arguments)
        return name, result

    def post_call_tools(
        self, client: "MCPClient", llm_tools: list[dict], caps: ServerCaps
    ) -> list[dict]:
        fresh = client.list_tools()
        excluded = {caps.act_tool} - {None}
        return [t for t in fresh if t["name"] not in excluded]


class ActMode:
    """LLM sees only the act tool + optional guide. One-shot proxy: the inner
    `tool` argument is the tool actually called (for scoring). Requires caps.act_tool."""

    name = "act"

    def setup(
        self, client: "MCPClient", caps: ServerCaps, extra_system: str = ""
    ) -> tuple[str, list[dict]]:
        if not caps.act_tool:
            raise ValueError(
                "act mode requires the server to expose an 'act' tool (see docs/GATING.md)"
            )
        tools = client.list_tools()
        llm_tools = [t for t in tools if t["name"] == caps.act_tool]

        parts = []
        if caps.guide_text:
            parts.append(caps.guide_text)
        parts.append(
            f"Call any tool through `{caps.act_tool}`. "
            "The guide above documents every tool and its argument shape."
        )
        if extra_system:
            parts.append(extra_system)
        parts.append(_ANSWER_FORMAT)
        return "\n\n".join(parts), llm_tools

    def execute(
        self,
        client: "MCPClient",
        name: str,
        arguments: dict,
        llm_tools: list[dict],
        instr: ModeInstrumentation,
        caps: ServerCaps,
    ) -> tuple[str, str]:
        inner_tool = str(arguments.get("tool", name))
        result = client.call_tool(name, arguments)
        return inner_tool, result

    def post_call_tools(
        self, client: "MCPClient", llm_tools: list[dict], caps: ServerCaps
    ) -> list[dict]:
        return llm_tools  # static


# ── Factory ────────────────────────────────────────────────────────────────────

_MODE_CLASSES: dict[str, type] = {
    "full": FullMode,
    "toggle": ToggleMode,
    "act": ActMode,
}


def get_mode(mode_name: str, caps: ServerCaps) -> FullMode | ToggleMode | ActMode:
    """Return a mode strategy, validating that the server supports it."""
    cls = _MODE_CLASSES.get(mode_name)
    if cls is None:
        raise ValueError(f"Unknown mode: {mode_name!r}. Valid modes: {list(_MODE_CLASSES)}")

    # Validate capability requirements up-front
    if mode_name == "toggle" and not caps.toggle_tool:
        raise ValueError(
            "toggle mode requires the server to expose a 'toggle' tool (see docs/GATING.md)"
        )
    if mode_name == "act" and not caps.act_tool:
        raise ValueError(
            "act mode requires the server to expose an 'act' tool (see docs/GATING.md)"
        )

    return cls()
