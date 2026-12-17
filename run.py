"""Jarvis entry point.  python run.py"""
import ctypes
import sys
from pathlib import Path

# Screen coordinates in real pixels (otherwise offset with Windows 125/150 % scaling)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# Started with pythonw (no console): write logs to data/jarvis.log
if sys.stdout is None or sys.stderr is None:
    (ROOT / "data").mkdir(exist_ok=True)
    _log = open(ROOT / "data" / "jarvis.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

import uvicorn  # noqa: E402

from jarvis.config import CONFIG_PATH, load_config  # noqa: E402

if __name__ == "__main__":
    cfg = load_config()
    if sys.stdout:
        print("=" * 60)
        print(f"  JARVIS online -> http://{cfg['host']}:{cfg['port']}")
        print(f"  Password: see {CONFIG_PATH}")
        print(f"  Engine: {cfg.get('backend', 'claude_code')}")
        if cfg.get("backend") == "api" and not cfg.get("anthropic_api_key"):
            print("  ! No API key: set it in Settings on the dashboard")
        print("=" * 60)
    uvicorn.run("jarvis.server:app", host=cfg["host"], port=int(cfg["port"]), log_level="warning",
                proxy_headers=True, forwarded_allow_ips="127.0.0.1", timeout_graceful_shutdown=2)
