"""Tests for MCP-agnostic path using the fake server.

No just-calculate-mcp binary or API key required.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.mcp_client import MCPClient
from src.modes import auto_detect_modes, discover_capabilities, get_mode

FAKE_SERVER = [sys.executable, str(Path(__file__).parent / "fake_server.py")]


@pytest.fixture
def fake_client():
    with MCPClient(FAKE_SERVER[0], FAKE_SERVER[1:]) as client:
        client.initialize()
        yield client


def test_fake_initialize(fake_client):
    pass  # fixture itself exercises initialize


def test_fake_list_tools(fake_client):
    tools = fake_client.list_tools()
    names = {t["name"] for t in tools}
    assert "echo" in names
    assert "add" in names


def test_fake_call_echo(fake_client):
    result = fake_client.call_tool("echo", {"message": "hello"})
    assert "hello" in result


def test_fake_call_add(fake_client):
    result = fake_client.call_tool("add", {"a": 3, "b": 4})
    assert "7" in result


def test_fake_list_resources_returns_empty(fake_client):
    resources = fake_client.list_resources()
    assert resources == []


def test_fake_discover_no_gating(fake_client):
    caps = discover_capabilities(fake_client, {})
    assert caps.toggle_tool is None
    assert caps.act_tool is None
    assert caps.guide_text is None
    assert len(caps.all_tools) == 2


def test_fake_auto_detect_modes(fake_client):
    caps = discover_capabilities(fake_client, {})
    modes = auto_detect_modes(caps)
    assert modes == ["full"]


def test_fake_full_mode_works(fake_client):
    caps = discover_capabilities(fake_client, {})
    strategy = get_mode("full", caps)
    system_prompt, llm_tools = strategy.setup(fake_client, caps)
    assert len(llm_tools) == 2
    assert any(t["name"] == "add" for t in llm_tools)


def test_fake_toggle_mode_raises(fake_client):
    caps = discover_capabilities(fake_client, {})
    with pytest.raises(ValueError, match="toggle"):
        get_mode("toggle", caps)


def test_fake_act_mode_raises(fake_client):
    caps = discover_capabilities(fake_client, {})
    with pytest.raises(ValueError, match="act"):
        get_mode("act", caps)
