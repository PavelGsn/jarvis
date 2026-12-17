"""Jarvis configuration: data/config.json (created on first launch)."""
import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SHOTS = DATA / "shots"
UPLOADS = DATA / "uploads"
CONFIG_PATH = DATA / "config.json"

DEFAULTS = {
    # 127.0.0.1 = reachable only through "tailscale serve" (recommended).
    # Use your Tailscale IP (100.x.y.z) or 0.0.0.0 to listen on the network instead.
    "host": "127.0.0.1",
    "port": 8765,
    "password": "",
    # "claude_code" = runs through Claude Code and your Claude subscription (no API key)
    # "api"         = direct Anthropic API, billed per use (API key required)
    "backend": "claude_code",
    "claude_path": "",  # empty = auto-detect the "claude" command
    "model": "",  # empty = Claude Code's default model; otherwise e.g. claude-opus-5-5, claude-sonnet-5-5
    "effort": "medium",  # low | medium | high | xhigh | max
    # --- only used with backend "api" ---
    "anthropic_api_key": "",  # empty = ANTHROPIC_API_KEY environment variable
    "fallbacks": True,  # server-side fallback if the model refuses a request
    "compaction": True,  # automatic summary of long conversations
    "max_steps": 60,  # max tool round-trips per message
    "screenshot_max_width": 1568,
}


def load_config() -> dict:
    for d in (DATA, SHOTS, UPLOADS):
        d.mkdir(parents=True, exist_ok=True)
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    changed = not CONFIG_PATH.exists()
    if not cfg.get("password"):
        cfg["password"] = secrets.token_urlsafe(12)
        changed = True
    if not cfg.get("session_secret"):
        cfg["session_secret"] = secrets.token_hex(32)
        changed = True
    if changed:
        save_config(cfg)
    if not cfg.get("anthropic_api_key"):
        cfg["anthropic_api_key"] = os.environ.get("ANTHROPIC_API_KEY", "")
    return cfg


def save_config(cfg: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
