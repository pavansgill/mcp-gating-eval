"""Minimal stdio MCP server for offline testing.

Implements only the tools `echo` and `add`. No toggle, no act, no resources.
Run as: python tests/fake_server.py
"""

import json
import sys


TOOLS = [
    {
        "name": "echo",
        "description": "Echo the input message back.",
        "inputSchema": {
            "type": "object",
            "properties": {"message": {"type": "string", "description": "The message to echo"}},
            "required": ["message"],
        },
    },
    {
        "name": "add",
        "description": "Add two numbers together.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "First number"},
                "b": {"type": "number", "description": "Second number"},
            },
            "required": ["a", "b"],
        },
    },
]


def _respond(req_id, result):
    obj = {"jsonrpc": "2.0", "id": req_id, "result": result}
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def _error(req_id, code, message):
    obj = {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {})

        if method == "initialize":
            _respond(
                req_id,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "fake-server", "version": "0.1.0"},
                },
            )

        elif method == "notifications/initialized":
            pass  # notification — no response

        elif method == "tools/list":
            _respond(req_id, {"tools": TOOLS})

        elif method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments", {})
            if name == "echo":
                text = str(args.get("message", ""))
                _respond(req_id, {"content": [{"type": "text", "text": text}]})
            elif name == "add":
                total = float(args.get("a", 0)) + float(args.get("b", 0))
                _respond(req_id, {"content": [{"type": "text", "text": str(total)}]})
            else:
                _error(req_id, -32601, f"Unknown tool: {name!r}")

        elif req_id is not None:
            _error(req_id, -32601, f"Method not found: {method!r}")


if __name__ == "__main__":
    main()
