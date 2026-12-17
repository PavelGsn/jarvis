"""Tools exposed to Claude: definitions + execution."""
from __future__ import annotations

import base64
import json
import os
import time
import uuid
from pathlib import Path

from . import pc

DOWNLOADS: dict[str, str] = {}  # id -> absolute path, files sent to the phone


def _schema(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


TOOLS = [
    {
        "name": "screenshot",
        "description": (
            "Captures the PC screen and shows it to you. Use it to see what is happening before/after an action "
            "(clicking, checking that an app is open...). x/y coordinates of the other tools are pixels of the "
            "LATEST screenshot. send_to_user=true also shows the image on the user's phone "
            "(do it when they ask for a screenshot or to show them a result)."
        ),
        "input_schema": _schema({
            "monitor": {"type": "integer", "description": "1 = main screen (default), 2 = second screen, 0 = all"},
            "send_to_user": {"type": "boolean", "description": "Show the screenshot to the user"},
        }),
    },
    {
        "name": "mouse",
        "description": (
            "Controls the mouse. x,y = pixels in the latest screenshot (converted automatically). "
            "Actions: click, double_click, right_click, middle_click, move, drag (to to_x,to_y), "
            "scroll_up, scroll_down (amount = wheel notches), mouse_down, mouse_up. "
            "Without x/y, acts at the current cursor position. Take a screenshot afterwards to check."
        ),
        "input_schema": _schema({
            "action": {"type": "string", "enum": ["click", "double_click", "right_click", "middle_click", "move",
                                                  "drag", "scroll_up", "scroll_down", "mouse_down", "mouse_up"]},
            "x": {"type": "number"}, "y": {"type": "number"},
            "to_x": {"type": "number"}, "to_y": {"type": "number"},
            "amount": {"type": "integer", "description": "Wheel notches (default 5)"},
        }, ["action"]),
    },
    {
        "name": "type_text",
        "description": (
            "Types text on the keyboard into the active window, exactly like the user (accents, emojis OK). "
            "Click into the right field first. \\n presses Enter. method='paste' pastes through the clipboard "
            "(faster for long texts, but some games/apps don't accept it)."
        ),
        "input_schema": _schema({
            "text": {"type": "string"},
            "method": {"type": "string", "enum": ["keys", "paste"]},
        }, ["text"]),
    },
    {
        "name": "press_keys",
        "description": (
            "Presses keys/shortcuts. Examples: 'enter', 'esc', 'ctrl+c', 'alt+tab', 'win+d', "
            "'win+r', 'ctrl+shift+esc', 'alt+f4', 'f11', 'ctrl+l'. Several combos separated by spaces "
            "run in sequence: 'ctrl+a backspace'. Keys: a-z, 0-9, f1-f24, up/down/left/right, tab, "
            "space, backspace, delete, home, end, pageup, pagedown, win, ctrl, alt, shift, playpause, volumeup..."
        ),
        "input_schema": _schema({
            "keys": {"type": "string"},
            "repeat": {"type": "integer", "description": "Repeat the sequence N times (default 1)"},
        }, ["keys"]),
    },
    {
        "name": "hold_key",
        "description": "Holds a key down for N seconds (e.g. 'w' to move forward in a game).",
        "input_schema": _schema({"key": {"type": "string"}, "seconds": {"type": "number"}}, ["key", "seconds"]),
    },
    {
        "name": "launch_app",
        "description": (
            "Launches an app by its name as shown in the Start menu (e.g. 'Discord', 'Google Chrome', "
            "'Spotify', 'Steam', 'Notepad', 'calc'), or an .exe path, or a URL / protocol "
            "(steam://rungameid/730, ms-settings:display). Fuzzy matching included."
        ),
        "input_schema": _schema({
            "name": {"type": "string"},
            "args": {"type": "string", "description": "Command-line arguments (optional)"},
        }, ["name"]),
    },
    {
        "name": "search_apps",
        "description": "Searches the installed apps (Start menu). Empty query = list.",
        "input_schema": _schema({"query": {"type": "string"}}),
    },
    {
        "name": "open_url",
        "description": "Opens a URL in the browser (default, or browser='chrome'/'edge'/'firefox').",
        "input_schema": _schema({"url": {"type": "string"}, "browser": {"type": "string"}}, ["url"]),
    },
    {
        "name": "windows",
        "description": (
            "Manages windows. action=list (lists open windows, the active one is marked), or "
            "focus / minimize / maximize / restore / close with query = part of the title or process name."
        ),
        "input_schema": _schema({
            "action": {"type": "string", "enum": ["list", "focus", "minimize", "maximize", "restore", "close"]},
            "query": {"type": "string"},
        }, ["action"]),
    },
    {
        "name": "processes",
        "description": "action=list (optional filter, sorted by RAM) or kill (target = name e.g. 'chrome.exe' or PID).",
        "input_schema": _schema({
            "action": {"type": "string", "enum": ["list", "kill"]},
            "filter": {"type": "string"}, "target": {"type": "string"},
        }, ["action"]),
    },
    {
        "name": "run_powershell",
        "description": (
            "Runs a PowerShell command (Windows PowerShell 5.1) on the PC with the user's rights and "
            "returns the output. For anything the other tools don't cover: files, network, settings, "
            "scripts, winget, etc. To start a program without waiting: Start-Process. "
            "Avoid interactive commands (they block until the timeout)."
        ),
        "input_schema": _schema({
            "command": {"type": "string"},
            "timeout": {"type": "integer", "description": "Seconds (default 60, max 600)"},
        }, ["command"]),
    },
    {
        "name": "system_info",
        "description": "PC status: CPU, RAM, disks, GPU, battery, uptime, screens, time.",
        "input_schema": _schema({}),
    },
    {
        "name": "volume",
        "description": "PC volume: set (level 0-100), up/down (level = step, default 10), mute, unmute, toggle_mute, get.",
        "input_schema": _schema({
            "action": {"type": "string", "enum": ["set", "up", "down", "mute", "unmute", "toggle_mute", "get"]},
            "level": {"type": "integer"},
        }, ["action"]),
    },
    {
        "name": "media",
        "description": "Global media control (Spotify, YouTube...): play_pause, next, previous, stop.",
        "input_schema": _schema({"action": {"type": "string", "enum": ["play_pause", "next", "previous", "stop"]}},
                                ["action"]),
    },
    {
        "name": "clipboard",
        "description": "Reads (get) or fills (set) the PC clipboard.",
        "input_schema": _schema({"action": {"type": "string", "enum": ["get", "set"]}, "text": {"type": "string"}},
                                ["action"]),
    },
    {
        "name": "files",
        "description": (
            "Files: list (folder), read (text file), write (create/overwrite, append=true to append), "
            "send_to_user (sends the file to the user's phone so they can download it). "
            "Paths accept ~ and %VARIABLES%."
        ),
        "input_schema": _schema({
            "action": {"type": "string", "enum": ["list", "read", "write", "send_to_user"]},
            "path": {"type": "string"}, "content": {"type": "string"}, "append": {"type": "boolean"},
        }, ["action", "path"]),
    },
    {
        "name": "view_image",
        "description": "Looks at an image file on the PC (photo sent by the user, image on disk...).",
        "input_schema": _schema({"path": {"type": "string"}, "send_to_user": {"type": "boolean"}}, ["path"]),
    },
    {
        "name": "speak",
        "description": "Makes the PC speak out loud (text-to-speech on the speakers).",
        "input_schema": _schema({"text": {"type": "string"}}, ["text"]),
    },
    {
        "name": "power",
        "description": (
            "Power: lock, sleep, shutdown (in 60 s), restart (in 60 s), logoff, cancel. "
            "WARNING: lock/sleep/shutdown/restart/logoff cut your control of the PC (Jarvis can no longer see the "
            "screen, or stops). Ask the user for confirmation first, unless they explicitly asked for it."
        ),
        "input_schema": _schema({"action": {"type": "string", "enum": ["lock", "sleep", "shutdown", "restart",
                                                                       "logoff", "cancel"]}}, ["action"]),
    },
    {
        "name": "wait",
        "description": "Waits N seconds (max 60), e.g. for an app or a page to load.",
        "input_schema": _schema({"seconds": {"type": "number"}}, ["seconds"]),
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}


def _txt(s) -> list[dict]:
    if not isinstance(s, str):
        s = json.dumps(s, ensure_ascii=False, indent=1)
    if len(s) > 25000:
        s = s[:25000] + "\n…(output truncated)"
    return [{"type": "text", "text": s or "(empty)"}]


def _img_block(data: bytes, media_type: str = "image/jpeg") -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                        "data": base64.standard_b64encode(data).decode()}}


def register_download(path: str) -> str:
    did = uuid.uuid4().hex
    DOWNLOADS[did] = str(Path(path).resolve())
    return did


def execute(name: str, args: dict, cfg: dict) -> tuple[list[dict], list[dict], str]:
    """Runs a tool. Returns (content for Claude, UI events, short summary)."""
    ui: list[dict] = []
    if name == "screenshot":
        mon = int(args.get("monitor", 1))
        s = pc.screenshot(mon, cfg.get("screenshot_max_width", 1568))
        if args.get("send_to_user"):
            ui.append({"type": "image", "src": f"/api/shots/{s['file']}"})
        note = (f"Screenshot {s['width']}x{s['height']} (real screen {s['real_width']}x{s['real_height']}). "
                f"Coordinates for mouse = pixels of this image.")
        if s.get("desktop") == "Screen-saver":
            note += (" The screen saver is showing: this screenshot shows it without closing it. "
                     "The next mouse/keyboard action will close it without being performed: take a new screenshot then.")
        return [_img_block(s["jpeg"]), {"type": "text", "text": note}], ui, f"{s['real_width']}x{s['real_height']}"

    if name == "mouse":
        r = pc.mouse(args["action"], args.get("x"), args.get("y"), args.get("to_x"), args.get("to_y"),
                     int(args.get("amount", 5)))
        return _txt(r), ui, r

    if name == "type_text":
        r = pc.type_text(args["text"], method=args.get("method", "keys"))
        return _txt(r), ui, r

    if name == "press_keys":
        r = pc.press_keys(args["keys"], int(args.get("repeat", 1)))
        return _txt(r), ui, r

    if name == "hold_key":
        r = pc.hold_key(args["key"], float(args["seconds"]))
        return _txt(r), ui, r

    if name == "launch_app":
        r = pc.launch_app(args["name"], args.get("args", ""))
        return _txt(r), ui, r

    if name == "search_apps":
        apps = pc.search_apps(args.get("query", ""), limit=40)
        return _txt([a["name"] for a in apps]), ui, f"{len(apps)} apps"

    if name == "open_url":
        r = pc.open_url(args["url"], args.get("browser", ""))
        return _txt(r), ui, r

    if name == "windows":
        if args["action"] == "list":
            ws = pc.list_windows()
            slim = [{"title": w["title"][:90], "process": w["process"], "focused": w["focused"] or None,
                     "minimized": w["minimized"] or None} for w in ws]
            return _txt([{k: v for k, v in w.items() if v is not None} for w in slim]), ui, f"{len(ws)} windows"
        r = pc.window_action(args["action"], args.get("query", ""))
        return _txt(r), ui, r

    if name == "processes":
        if args["action"] == "kill":
            r = pc.kill_process(args.get("target", ""))
            return _txt(r), ui, r
        ps = pc.list_processes(args.get("filter", ""))
        return _txt(ps), ui, f"{len(ps)} processes"

    if name == "run_powershell":
        r = pc.run_powershell(args["command"], max(1, min(int(args.get("timeout", 60)), 600)))
        out = r["stdout"]
        if r["stderr"].strip():
            out += "\n[stderr]\n" + r["stderr"]
        out = f"[exit {r['exit_code']}]\n" + out
        return _txt(out), ui, f"exit {r['exit_code']}"

    if name == "system_info":
        info = pc.system_info()
        return _txt(info), ui, f"CPU {info['cpu_percent']}% · RAM {info['ram_percent']}%"

    if name == "volume":
        r = pc.volume(args["action"], args.get("level"))
        return _txt(r), ui, r

    if name == "media":
        r = pc.media(args["action"])
        return _txt(r), ui, r

    if name == "clipboard":
        r = pc.clipboard(args["action"], args.get("text", ""))
        return _txt(r), ui, "read" if args["action"] == "get" else "set"

    if name == "files":
        act, path = args["action"], args["path"]
        if act == "list":
            items = pc.list_dir(path)
            return _txt(items), ui, f"{len(items)} items"
        if act == "read":
            return _txt(pc.read_text(path)), ui, "read"
        if act == "write":
            r = pc.write_text(path, args.get("content", ""), bool(args.get("append")))
            return _txt(r), ui, r
        if act == "send_to_user":
            p = Path(os.path.expandvars(os.path.expanduser(path)))
            if not p.is_file():
                return _txt(f"File not found: {p}"), ui, "not found"
            did = register_download(str(p))
            ui.append({"type": "file", "name": p.name, "size": p.stat().st_size, "src": f"/api/download/{did}"})
            return _txt(f"File {p.name} sent to the user"), ui, p.name

    if name == "view_image":
        p = Path(os.path.expandvars(os.path.expanduser(args["path"])))
        data, mt = pc.image_file_for_model(str(p))
        if args.get("send_to_user"):
            did = register_download(str(p))
            ui.append({"type": "image", "src": f"/api/download/{did}"})
        return [_img_block(data, mt), {"type": "text", "text": f"Image {p.name}"}], ui, p.name

    if name == "speak":
        r = pc.speak(args["text"])
        return _txt(r), ui, "🔊"

    if name == "power":
        r = pc.power(args["action"])
        return _txt(r), ui, r

    if name == "wait":
        s = max(0.0, min(float(args["seconds"]), 60))
        time.sleep(s)
        return _txt(f"Waited {s}s"), ui, f"{s}s"

    return _txt(f"Unknown tool: {name}"), ui, "unknown"
