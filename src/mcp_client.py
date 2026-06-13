"""Generic stdio JSON-RPC 2.0 MCP client."""

from __future__ import annotations

import json
import os
import subprocess
import threading
from typing import Any


class MCPError(Exception):
    pass


class MCPTimeout(MCPError):
    pass


class MCPClient:
    """Spawns an MCP server as a subprocess and communicates via stdio JSON-RPC 2.0."""

    REQUEST_TIMEOUT = 15  # seconds

    def __init__(self, binary_path: str, args: list[str] | None = None):
        self._binary = binary_path
        self._args = args or []
        self._proc: subprocess.Popen | None = None
        self._id_counter = 0
        self._pending: dict[int, dict] = {}  # id -> {"result": ..., "event": threading.Event}
        self._reader_thread: threading.Thread | None = None
        self._running = False
        self.tools_dirty = False

    def _next_id(self) -> int:
        self._id_counter += 1
        return self._id_counter

    def _send(self, obj: dict) -> None:
        line = json.dumps(obj) + "\n"
        assert self._proc and self._proc.stdin
        self._proc.stdin.write(line.encode())
        self._proc.stdin.flush()

    def _reader_loop(self) -> None:
        assert self._proc and self._proc.stdout
        while self._running:
            raw = self._proc.stdout.readline()
            if not raw:
                break
            try:
                msg = json.loads(raw.decode().strip())
            except json.JSONDecodeError:
                continue

            if "id" not in msg:
                # Notification
                method = msg.get("method", "")
                if method == "notifications/tools/list_changed":
                    self.tools_dirty = True
                continue

            msg_id = msg["id"]
            if msg_id in self._pending:
                self._pending[msg_id]["result"] = msg
                self._pending[msg_id]["event"].set()

    def _request(self, method: str, params: dict | None = None) -> Any:
        req_id = self._next_id()
        event = threading.Event()
        self._pending[req_id] = {"result": None, "event": event}

        self._send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": params or {},
            }
        )

        if not event.wait(timeout=self.REQUEST_TIMEOUT):
            del self._pending[req_id]
            if self._proc:
                self._proc.kill()
            raise MCPTimeout(f"Request '{method}' timed out after {self.REQUEST_TIMEOUT}s")

        response = self._pending.pop(req_id)["result"]

        if "error" in response:
            err = response["error"]
            raise MCPError(f"JSON-RPC error {err.get('code')}: {err.get('message')}")

        return response.get("result")

    def _notify(self, method: str, params: dict | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def start(self) -> None:
        env = {**os.environ}
        self._proc = subprocess.Popen(
            [self._binary, *self._args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )
        self._running = True
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

    def initialize(self) -> dict:
        result = self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "mcp-gating-eval", "version": "0.1.0"},
            },
        )
        self._notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict]:
        result = self._request("tools/list")
        self.tools_dirty = False
        return result.get("tools", [])

    def call_tool(self, name: str, arguments: dict) -> str:
        try:
            result = self._request("tools/call", {"name": name, "arguments": arguments})
        except MCPError as e:
            return f"ERROR: {e}"

        content = result.get("content", [])
        parts = []
        for item in content:
            if item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "\n".join(parts) if parts else str(result)

    def list_resources(self) -> list[dict]:
        try:
            result = self._request("resources/list")
            return result.get("resources", [])
        except MCPError:
            return []

    def read_resource(self, uri: str) -> str:
        result = self._request("resources/read", {"uri": uri})
        contents = result.get("contents", [])
        parts = []
        for item in contents:
            if "text" in item:
                parts.append(item["text"])
        return "\n".join(parts)

    def close(self) -> None:
        self._running = False
        if self._proc:
            try:
                self._proc.stdin.close()  # type: ignore[union-attr]
            except Exception:
                pass
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None

    def __enter__(self) -> "MCPClient":
        self.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
