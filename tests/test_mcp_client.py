"""Smoke tests for MCPClient against the real just-calculate-mcp binary.

Requires the jcm binary. Set JCM_BINARY env var or build it at the default path.
These tests are skipped automatically when the binary is not found.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.mcp_client import MCPClient
from src.modes import auto_detect_modes, discover_capabilities

JCM_BINARY = os.environ.get(
    "JCM_BINARY",
    str(Path(__file__).parent / "../../just-calculate-mcp/target/release/just-calculate-mcp"),
)

pytestmark = pytest.mark.skipif(
    not Path(JCM_BINARY).exists(),
    reason=f"jcm binary not found at {JCM_BINARY}",
)


@pytest.fixture
def client():
    with MCPClient(JCM_BINARY) as c:
        c.initialize()
        yield c


def test_initialize(client):
    assert client._proc is not None
    assert client._proc.returncode is None


def test_default_tools_list_has_two_tools(client):
    tools = client.list_tools()
    names = {t["name"] for t in tools}
    assert len(tools) == 2, f"Expected 2 tools, got {len(tools)}: {names}"
    assert "toggle" in names
    assert "act" in names


def test_toggle_reveals_geometry(client):
    before = len(client.list_tools())
    result = client.call_tool("toggle", {"target": "geometry", "on": True})
    assert "ERROR" not in result
    after = len(client.list_tools())
    assert after > before, f"Tool list did not grow: before={before}, after={after}"


def test_act_computes_circle_area(client):
    # area_2d uses 'a' for the radius argument (not 'r')
    result = client.call_tool("act", {"tool": "area_2d", "args": {"shape": "circle", "a": 5}})
    assert "ERROR" not in result, f"Got error: {result}"
    assert "78.53" in result, f"Expected ~78.5398 in result, got: {result}"


def test_guide_resource_nonempty(client):
    guide = client.read_resource("calc://guide")
    assert len(guide) > 100, f"Guide too short ({len(guide)} chars)"


def test_list_resources_includes_guide(client):
    resources = client.list_resources()
    assert len(resources) > 0, "Expected at least one resource"
    uris = [r.get("uri", "") for r in resources]
    assert any("guide" in uri.lower() for uri in uris), f"No guide resource found: {uris}"


def test_discover_capabilities_jcm(client):
    caps = discover_capabilities(client, {})
    assert caps.toggle_tool == "toggle"
    assert caps.act_tool == "act"
    assert caps.guide_text is not None
    assert len(caps.guide_text) > 100


def test_auto_detect_modes_jcm(client):
    caps = discover_capabilities(client, {})
    modes = auto_detect_modes(caps)
    assert "full" in modes
    assert "toggle" in modes
    assert "act" in modes
