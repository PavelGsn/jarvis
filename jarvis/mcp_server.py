"""MCP server (stdio) that Claude Code starts to get the PC-control tools.

It is a plain relay: each tool call is forwarded to the Jarvis server (which runs the tool, shows
screenshots on the phone, etc.) through http://127.0.0.1:<port>/internal/tool, protected by a token.
No external dependency: the MCP protocol (JSON-RPC over stdin/stdout) is written by hand.
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.environ.get("JARVIS_URL", "http://127.0.0.1:8765")
TOKEN = os.environ.get("JARVIS_TOKEN", "")

stdin = sys.stdin.buffer
stdout = sys.stdout.buffer


def send(msg: dict) -> None:
    stdout.write(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")
    stdout.flush()


def call_jarvis(path: str, payload: dict | None = None, timeout: float = 900) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(URL + path, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json", "X-Jarvis-Internal": TOKEN})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def to_mcp_content(blocks: list[dict]) -> list[dict]:
    out = []
    for b in blocks:
        if b.get("type") == "image":
            src = b["source"]
            out.append({"type": "image", "data": src["data"], "mimeType": src.get("media_type", "image/jpeg")})
        else:
            out.append({"type": "text", "text": b.get("text", "")})
    return out


def handle(msg: dict) -> None:
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:  # notification
        return
    try:
        if method == "initialize":
            ver = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
            result = {"protocolVersion": ver, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "jarvis", "version": "1.0"},
                      "instructions": "Tools to control the user's Windows PC (screen, mouse, keyboard, "
                                      "apps, windows, sound...)."}
        elif method == "tools/list":
            tools = call_jarvis("/internal/tools", timeout=20)["tools"]
            result = {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"]}
                                for t in tools]}
        elif method == "tools/call":
            p = msg.get("params") or {}
            r = call_jarvis("/internal/tool", {"name": p.get("name"), "args": p.get("arguments") or {}})
            result = {"content": to_mcp_content(r["content"]), "isError": bool(r.get("is_error"))}
        elif method == "ping":
            result = {}
        else:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method: {method}"}})
            return
        send({"jsonrpc": "2.0", "id": mid, "result": result})
    except urllib.error.URLError as e:
        if method == "tools/call":
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"Jarvis server unreachable: {e}"}], "isError": True}})
        else:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(e)}})
    except Exception as e:  # noqa: BLE001
        send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"}})


def main() -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(msg, list):
            for m in msg:
                handle(m)
        else:
            handle(msg)


if __name__ == "__main__":
    main()
