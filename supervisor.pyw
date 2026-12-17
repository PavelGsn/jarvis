"""Keeps Jarvis alive: restarts run.py if it crashes. Started windowless (pythonw) at logon.
Standard library only: can run with the base Python, outside the venv."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "data" / "supervisor.log"
LOG.parent.mkdir(exist_ok=True)


def log(msg: str) -> None:
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


# Single supervisor instance (lock on a local port)
_lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    _lock.bind(("127.0.0.1", 47651))
except OSError:
    sys.exit(0)

# Run the base Python directly and point it at the venv (__PYVENV_LAUNCHER__): this is what the
# .venv\Scripts\pythonw.exe launcher does, without keeping a relay process in memory.
venv_pyw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
base = Path(getattr(sys, "_base_executable", sys.executable))
base_pyw = base.with_name("pythonw.exe")
if base_pyw.exists() and venv_pyw.exists():
    cmd = [str(base_pyw), str(ROOT / "run.py")]
    env = dict(os.environ, __PYVENV_LAUNCHER__=str(venv_pyw))
else:
    cmd = [str(venv_pyw if venv_pyw.exists() else sys.executable), str(ROOT / "run.py")]
    env = None

fails = 0
while True:
    start = time.time()
    log("starting Jarvis")
    code = subprocess.call(cmd, cwd=str(ROOT), env=env)
    log(f"Jarvis stopped (code {code})")
    fails = fails + 1 if time.time() - start < 30 else 0
    time.sleep(min(60, 3 + fails * 5))
