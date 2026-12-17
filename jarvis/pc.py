"""Windows PC control layer: screen, mouse, keyboard, windows, apps, system."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import difflib
import io
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid
import webbrowser
from pathlib import Path

import mss
import psutil
import pyautogui
import pyperclip
from PIL import Image

from .config import SHOTS

pyautogui.FAILSAFE = False  # nobody in front of the screen to use the "fail-safe corner"
pyautogui.PAUSE = 0.05

CREATE_NO_WINDOW = 0x08000000
user32 = ctypes.windll.user32


# ---------------------------------------------------------------- screen ---

class ScreenState:
    """Remembers the scale of the latest screenshot sent to Claude, to
    convert its coordinates (image pixels) into real screen pixels."""

    left = 0
    top = 0
    scale = 1.0
    width = 0
    height = 0


SCREEN = ScreenState()


class _Capturer:
    """Thread dedicated to screen captures, which follows the active Windows desktop.

    Windows shows the screen saver on a separate desktop ("Screen-saver"): from the normal desktop,
    BitBlt fails. Before each capture, this thread joins the desktop that currently receives the display
    (OpenInputDesktop + SetThreadDesktop), so the screen saver is captured too, without waking it up
    (no input is sent). The secure desktop (lock screen, UAC) stays out of reach: that is reserved
    for the SYSTEM account."""

    _ACCESS = 0x0001 | 0x0080 | 0x0100  # DESKTOP_READOBJECTS | WRITEOBJECTS | SWITCHDESKTOP

    def __init__(self) -> None:
        import queue

        self._u = ctypes.WinDLL("user32", use_last_error=True)
        u = self._u
        u.OpenInputDesktop.restype = wt.HANDLE
        u.OpenInputDesktop.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        u.SetThreadDesktop.argtypes = [wt.HANDLE]
        u.CloseDesktop.argtypes = [wt.HANDLE]
        u.GetUserObjectInformationW.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD,
                                                ctypes.POINTER(wt.DWORD)]
        self._jobs: queue.Queue = queue.Queue()
        self._sct = None
        self._desk = None  # handle we opened (None = the thread's original desktop)
        self.desktop = "Default"
        threading.Thread(target=self._loop, name="jarvis-capture", daemon=True).start()

    def _name(self, h) -> str:
        buf = ctypes.create_unicode_buffer(256)
        n = wt.DWORD()
        self._u.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(n))  # UOI_NAME
        return buf.value

    def _follow_input_desktop(self) -> None:
        h = self._u.OpenInputDesktop(0, False, self._ACCESS)
        if not h:  # secure desktop (Winlogon): out of reach, keep the current desktop
            self.desktop = "Winlogon"
            return
        name = self._name(h)
        if name == self.desktop and self._sct is not None:
            self._u.CloseDesktop(h)
            return
        if not self._u.SetThreadDesktop(h):
            self._u.CloseDesktop(h)
            return
        old, self._desk, self.desktop = self._desk, h, name
        if old:
            self._u.CloseDesktop(old)
        self._reset_mss()

    def _reset_mss(self) -> None:
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
        self._sct = (getattr(mss, "MSS", None) or mss.mss)()

    def _grab(self, monitor: int):
        self._follow_input_desktop()
        for attempt in range(2):
            try:
                mons = self._sct.monitors
                if monitor < 0 or monitor >= len(mons):
                    monitor = 1 if len(mons) > 1 else 0
                mon = dict(mons[monitor])
                raw = self._sct.grab(mon)
                break
            except Exception:
                if attempt or self.desktop == "Winlogon":
                    if self.desktop == "Winlogon":
                        raise RuntimeError("Screen locked or UAC prompt showing: cannot capture "
                                           "(Windows secure desktop).") from None
                    raise
                self._reset_mss()
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        pt = wt.POINT()
        cursor = (pt.x, pt.y) if self.desktop == "Default" and self._u.GetCursorPos(ctypes.byref(pt)) else None
        return img, mon, cursor, self.desktop

    def _loop(self) -> None:
        while True:
            fn, args, done = self._jobs.get()
            try:
                done.result = fn(*args)
            except BaseException as e:  # noqa: BLE001 - passed back to the caller
                done.error = e
            done.set()

    def call(self, fn, *args):
        done = threading.Event()
        done.result, done.error = None, None
        self._jobs.put((fn, args, done))
        if not done.wait(20):
            raise TimeoutError("Screen capture stuck")
        if done.error:
            raise done.error
        return done.result

    def grab(self, monitor: int = 1):
        return self.call(self._grab, monitor)

    def monitors(self) -> list[dict]:
        def f():
            self._follow_input_desktop()
            return [dict(m) for m in self._sct.monitors]
        return self.call(f)


_CAP: _Capturer | None = None
_CAP_LOCK = threading.Lock()


def _cap() -> _Capturer:
    global _CAP
    if _CAP is None:
        with _CAP_LOCK:
            if _CAP is None:
                _CAP = _Capturer()
    return _CAP


def monitors() -> list[dict]:
    return _cap().monitors()


def current_desktop() -> str:
    """Name of the desktop on screen: Default, Screen-saver or Winlogon (locked)."""
    cap = _cap()
    cap.call(cap._follow_input_desktop)
    return cap.desktop


def wake_screen() -> bool:
    """Closes the screen saver if it is showing (as if the mouse moved). Returns True if it was.
    Input simulated from the normal desktop does not reach the "Screen-saver" desktop, so the
    movement is sent from the capture thread, which sits on that desktop."""
    cap = _cap()
    if current_desktop() != "Screen-saver":
        return False

    def nudge():  # pause in between: otherwise Windows merges both moves into "no movement"
        pyautogui.moveRel(40, 0, _pause=False)
        time.sleep(0.15)
        pyautogui.moveRel(-40, 0, _pause=False)

    # A key press (Shift) does not wake every screen saver (e.g. Wallpaper Engine): mouse, then close.
    for attempt in (nudge, _close_screensaver_windows):
        cap.call(attempt)
        for _ in range(12):
            time.sleep(0.1)
            if current_desktop() != "Screen-saver":
                return True
    return True


def _close_screensaver_windows() -> None:
    """Last resort (documented by Microsoft): WM_CLOSE to the screen saver's windows.
    Called in the capture thread, so on the "Screen-saver" desktop. Only windows of a *.scr process
    are targeted, so nothing else is ever closed."""
    u = ctypes.WinDLL("user32")  # local instance: own argtypes without touching ctypes.windll.user32
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    u.GetThreadDesktop.restype = wt.HANDLE
    u.GetThreadDesktop.argtypes = [wt.DWORD]
    u.EnumDesktopWindows.argtypes = [wt.HANDLE, proto, wt.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    desk = u.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId())
    targets = []

    def cb(hwnd, _):
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            if psutil.Process(pid.value).name().lower().endswith(".scr"):
                targets.append(hwnd)
        except Exception:
            pass
        return True

    u.EnumDesktopWindows(desk, proto(cb), 0)
    for hwnd in targets:
        u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def _wake_first(fn):
    """If the screen saver is showing, mouse/keyboard input first closes it and the action is not
    performed: it would target the screen saver's picture, not the desktop underneath."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if wake_screen():
            return ("The screen saver was showing: it has just been closed, the action was NOT performed. "
                    "Take a new screenshot, then try again.")
        return fn(*a, **kw)
    return wrapper


def grab(monitor: int = 1) -> tuple[Image.Image, dict]:
    img, mon, _, _ = _cap().grab(monitor)
    return img, mon


def _draw_cursor(img: Image.Image, mon: dict, scale: float, pos: tuple[int, int] | None = None) -> None:
    if pos is None:
        return
    try:
        from PIL import ImageDraw

        x, y = pos
        cx, cy = (x - mon["left"]) * scale, (y - mon["top"]) * scale
        if 0 <= cx < img.width and 0 <= cy < img.height:
            d = ImageDraw.Draw(img)
            pts = [(cx, cy), (cx, cy + 18), (cx + 5, cy + 13), (cx + 12, cy + 13)]
            d.polygon(pts, fill="white", outline="black")
    except Exception:
        pass


def screenshot(monitor: int = 1, max_width: int = 1568, for_model: bool = True) -> dict:
    """Captures the screen. Returns the downscaled image (for Claude) + the
    full-resolution image saved on disk (for the phone)."""
    img, mon, cursor, desktop = _cap().grab(monitor)
    shot_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    full_path = SHOTS / f"{shot_id}.jpg"
    full = img.copy()
    _draw_cursor(full, mon, 1.0, cursor)
    full.save(full_path, "JPEG", quality=82)

    scale = min(1.0, max_width / img.width)
    small = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS) if scale < 1 else img
    _draw_cursor(small, mon, scale, cursor)
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=70)

    if for_model:
        SCREEN.left, SCREEN.top, SCREEN.scale = mon["left"], mon["top"], scale
        SCREEN.width, SCREEN.height = small.width, small.height
    return {
        "id": shot_id,
        "file": full_path.name,
        "jpeg": buf.getvalue(),
        "width": small.width,
        "height": small.height,
        "real_width": img.width,
        "real_height": img.height,
        "desktop": desktop,
    }


def live_jpeg(monitor: int = 1, width: int = 1280, quality: int = 60) -> bytes:
    return live_jpeg_with_desktop(monitor, width, quality)[0]


def live_jpeg_with_desktop(monitor: int = 1, width: int = 1280, quality: int = 60) -> tuple[bytes, str]:
    """Live view image + name of the desktop on screen (Default / Screen-saver)."""
    img, mon, cursor, desktop = _cap().grab(monitor)
    scale = min(1.0, width / img.width)
    if scale < 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.BILINEAR)
    _draw_cursor(img, mon, scale, cursor)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), desktop


def to_real(x: float, y: float) -> tuple[int, int]:
    """Coordinates of the latest screenshot -> real screen pixels."""
    if SCREEN.width:
        return round(SCREEN.left + x / SCREEN.scale), round(SCREEN.top + y / SCREEN.scale)
    return round(x), round(y)


def ratio_to_real(rx: float, ry: float, monitor: int = 1) -> tuple[int, int]:
    mons = monitors()
    mon = mons[monitor] if 0 <= monitor < len(mons) else mons[0]
    return round(mon["left"] + rx * mon["width"]), round(mon["top"] + ry * mon["height"])


# ----------------------------------------------------------------- mouse ---

@_wake_first
def mouse(action: str, x: float | None = None, y: float | None = None, to_x: float | None = None,
          to_y: float | None = None, amount: int = 5, real_coords: bool = False) -> str:
    conv = (lambda a, b: (round(a), round(b))) if real_coords else to_real
    pos = conv(x, y) if x is not None and y is not None else None
    if action in ("click", "left_click"):
        pyautogui.click(*(pos or ()))
    elif action == "double_click":
        pyautogui.doubleClick(*(pos or ()))
    elif action == "right_click":
        pyautogui.rightClick(*(pos or ()))
    elif action == "middle_click":
        pyautogui.middleClick(*(pos or ()))
    elif action == "move":
        if not pos:
            return "Error: x and y required"
        pyautogui.moveTo(*pos, duration=0.15)
    elif action == "drag":
        if not pos or to_x is None or to_y is None:
            return "Error: x, y, to_x, to_y required"
        end = conv(to_x, to_y)
        pyautogui.moveTo(*pos)
        pyautogui.dragTo(*end, duration=0.4, button="left")
    elif action == "scroll_up":
        if pos:
            pyautogui.moveTo(*pos)
        pyautogui.scroll(amount * 120)
    elif action == "scroll_down":
        if pos:
            pyautogui.moveTo(*pos)
        pyautogui.scroll(-amount * 120)
    elif action == "mouse_down":
        pyautogui.mouseDown(*(pos or ()))
    elif action == "mouse_up":
        pyautogui.mouseUp(*(pos or ()))
    else:
        return f"Unknown mouse action: {action}"
    cx, cy = pyautogui.position()
    return f"OK ({action}) — cursor at ({cx}, {cy}) real pixels"


# -------------------------------------------------------------- keyboard ---

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


def _send_unicode_char(ch: str) -> None:
    code_units = ch.encode("utf-16-le")
    for i in range(0, len(code_units), 2):
        unit = int.from_bytes(code_units[i:i + 2], "little")
        down = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, None)))
        up = INPUT(type=INPUT_KEYBOARD,
                   u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)))
        arr = (INPUT * 2)(down, up)
        user32.SendInput(2, arr, ctypes.sizeof(INPUT))


@_wake_first
def type_text(text: str, interval: float = 0.008, method: str = "keys") -> str:
    """Types text like a human (Unicode: accents, emojis OK).
    method='paste' pastes through the clipboard (fast for long texts)."""
    if method == "paste":
        old = None
        try:
            old = pyperclip.paste()
        except Exception:
            pass
        pyperclip.copy(text)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.15)
        if old is not None:
            try:
                pyperclip.copy(old)
            except Exception:
                pass
        return f"Pasted {len(text)} characters"
    for ch in text:
        if ch == "\n":
            pyautogui.press("enter")
        elif ch == "\t":
            pyautogui.press("tab")
        else:
            _send_unicode_char(ch)
        if interval:
            time.sleep(interval)
    return f"Typed {len(text)} characters"


KEY_ALIASES = {
    "win": "winleft", "windows": "winleft", "super": "winleft", "cmd": "winleft", "meta": "winleft",
    "control": "ctrl", "ctl": "ctrl", "escape": "esc", "return": "enter", "del": "delete",
    "pgup": "pageup", "pgdn": "pagedown", "page_up": "pageup", "page_down": "pagedown",
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "bksp": "backspace", "ins": "insert", "spacebar": "space", "printscreen": "printscreen",
    "play_pause": "playpause", "next": "nexttrack", "prev": "prevtrack", "previous": "prevtrack",
    "vol_up": "volumeup", "vol_down": "volumedown", "mute": "volumemute", "altgr": "altright",
}


def _norm_key(k: str) -> str:
    k = k.strip().lower()
    return KEY_ALIASES.get(k, k)


@_wake_first
def press_keys(keys: str, repeat: int = 1) -> str:
    """keys: 'enter', 'ctrl+c', 'alt+tab', 'win+r', 'ctrl+shift+esc'.
    Several combos separated by spaces: 'ctrl+a backspace'."""
    done = []
    for _ in range(max(1, min(repeat, 100))):
        for combo in keys.split():
            parts = [_norm_key(p) for p in combo.split("+") if p.strip()]
            bad = [p for p in parts if p not in pyautogui.KEYBOARD_KEYS]
            if bad:
                return f"Unknown key(s): {bad}"
            if len(parts) == 1:
                pyautogui.press(parts[0])
            else:
                pyautogui.hotkey(*parts)
            done.append("+".join(parts))
            time.sleep(0.05)
    return "Keys sent: " + " ".join(done)


@_wake_first
def hold_key(key: str, seconds: float) -> str:
    k = _norm_key(key)
    if k not in pyautogui.KEYBOARD_KEYS:
        return f"Unknown key: {k}"
    pyautogui.keyDown(k)
    time.sleep(max(0.0, min(seconds, 30)))
    pyautogui.keyUp(k)
    return f"Held {k} for {seconds}s"


# --------------------------------------------------------------- windows ---

def _win32():
    import win32con
    import win32gui
    import win32process
    return win32gui, win32con, win32process


def list_windows() -> list[dict]:
    win32gui, _, win32process = _win32()
    out = []
    fg = win32gui.GetForegroundWindow()

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title.strip():
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            pname = psutil.Process(pid).name()
        except Exception:
            pid, pname = 0, "?"
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        if r - l <= 1 or b - t <= 1:
            return True
        out.append({
            "hwnd": hwnd, "title": title, "process": pname, "pid": pid,
            "minimized": bool(win32gui.IsIconic(hwnd)), "focused": hwnd == fg,
            "rect": [l, t, r, b],
        })
        return True

    win32gui.EnumWindows(cb, None)
    return out


def _find_window(query: str) -> dict | None:
    q = query.lower().strip()
    wins = list_windows()
    for w in wins:
        if str(w["hwnd"]) == q:
            return w
    for w in wins:
        if q in w["title"].lower():
            return w
    for w in wins:
        if q in w["process"].lower():
            return w
    titles = [w["title"].lower() for w in wins]
    m = difflib.get_close_matches(q, titles, n=1, cutoff=0.4)
    if m:
        return wins[titles.index(m[0])]
    return None


def window_action(action: str, query: str) -> str:
    win32gui, win32con, _ = _win32()
    w = _find_window(query)
    if not w:
        return f"No window matches \"{query}\""
    h = w["hwnd"]
    if action == "focus":
        if win32gui.IsIconic(h):
            win32gui.ShowWindow(h, win32con.SW_RESTORE)
        try:
            pyautogui.press("alt")  # unlocks SetForegroundWindow
            win32gui.SetForegroundWindow(h)
        except Exception:
            win32gui.ShowWindow(h, win32con.SW_MINIMIZE)
            win32gui.ShowWindow(h, win32con.SW_RESTORE)
    elif action == "minimize":
        win32gui.ShowWindow(h, win32con.SW_MINIMIZE)
    elif action == "maximize":
        win32gui.ShowWindow(h, win32con.SW_MAXIMIZE)
    elif action == "restore":
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
    elif action == "close":
        win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
    else:
        return f"Unknown window action: {action}"
    return f"{action} → \"{w['title']}\" ({w['process']})"


# ------------------------------------------------------------------ apps ---

_apps_cache: dict = {"t": 0, "apps": []}


def run_powershell(command: str, timeout: int = 60) -> dict:
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + command
    try:
        p = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
            capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        return {"exit_code": p.returncode, "stdout": out, "stderr": err}
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace")
        return {"exit_code": None, "stdout": out, "stderr": f"Timed out after {timeout}s (process killed)"}


def installed_apps(refresh: bool = False) -> list[dict]:
    if refresh or time.time() - _apps_cache["t"] > 600 or not _apps_cache["apps"]:
        r = run_powershell("Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress", timeout=40)
        try:
            data = json.loads(r["stdout"] or "[]")
            if isinstance(data, dict):
                data = [data]
            _apps_cache["apps"] = [{"name": a["Name"], "id": a["AppID"]} for a in data if a.get("Name")]
            _apps_cache["t"] = time.time()
        except Exception:
            pass
    return _apps_cache["apps"]


def search_apps(query: str = "", limit: int = 30) -> list[dict]:
    apps = installed_apps()
    if not query:
        return apps[:limit]
    q = query.lower()
    scored = []
    for a in apps:
        n = a["name"].lower()
        if n == q:
            s = 3.0
        elif n.startswith(q):
            s = 2.0
        elif q in n:
            s = 1.5
        else:
            s = difflib.SequenceMatcher(None, q, n).ratio()
        scored.append((s, a))
    scored.sort(key=lambda t: -t[0])
    return [a for s, a in scored if s >= 0.5][:limit]


def launch_app(name: str, args: str = "") -> str:
    """Launches an app by name (Start menu), a path, a URL or a protocol."""
    target = name.strip()
    low = target.lower()
    if "://" in target or low.startswith(("ms-settings:", "steam:", "roblox:", "discord:", "spotify:", "mailto:")):
        os.startfile(target)
        return f"Opened: {target}"
    if os.path.exists(target):
        if args:
            subprocess.Popen(f'"{target}" {args}', creationflags=0)
        else:
            os.startfile(target)
        return f"Launched: {target}"
    matches = search_apps(target, limit=5)
    if matches and not args:
        app = matches[0]
        if os.path.isfile(app["id"]):
            os.startfile(app["id"])
        else:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['id']}"])
        alts = ", ".join(m["name"] for m in matches[1:4])
        return f"Launched: {app['name']}" + (f" (other matches: {alts})" if alts else "")
    exe = shutil.which(target) or shutil.which(target + ".exe")
    if exe:
        subprocess.Popen(f'"{exe}" {args}'.strip())
        return f"Launched: {exe} {args}".strip()
    if matches:
        app = matches[0]
        if os.path.exists(app["id"]):
            subprocess.Popen(f'"{app["id"]}" {args}')
            return f"Launched: {app['name']} {args}"
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['id']}"])
        return f"Launched: {app['name']} (arguments ignored: use run_powershell if needed)"
    try:
        os.startfile(target)
        return f"Opened through the shell: {target}"
    except OSError as e:
        return f"Not found: \"{name}\" ({e}). Try search_apps to see the exact names."


def open_url(url: str, browser: str = "") -> str:
    if not url.startswith(("http://", "https://")) and "://" not in url:
        url = "https://" + url
    if browser:
        exe = {"chrome": "chrome", "edge": "msedge", "firefox": "firefox"}.get(browser.lower(), browser)
        try:
            subprocess.Popen(["cmd", "/c", "start", "", exe, url], creationflags=CREATE_NO_WINDOW)
            return f"Opened in {browser}: {url}"
        except Exception:
            pass
    webbrowser.open(url)
    return f"Opened: {url}"


# ------------------------------------------------------------- processes ---

def list_processes(filter_: str = "", limit: int = 40) -> list[dict]:
    procs = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "username"]):
        try:
            name = p.info["name"] or ""
            if filter_ and filter_.lower() not in name.lower():
                continue
            procs.append({"pid": p.info["pid"], "name": name,
                          "ram_mb": round((p.info["memory_info"].rss if p.info["memory_info"] else 0) / 1e6)})
        except Exception:
            pass
    procs.sort(key=lambda d: -d["ram_mb"])
    return procs[:limit]


def kill_process(target: str) -> str:
    killed = []
    me = os.getpid()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if p.info["pid"] == me:
                continue
            if (target.isdigit() and p.info["pid"] == int(target)) or (
                    not target.isdigit() and (p.info["name"] or "").lower() in (target.lower(), target.lower() + ".exe")):
                p.kill()
                killed.append(f"{p.info['name']} ({p.info['pid']})")
        except Exception as e:
            killed.append(f"failed {p.info.get('name')}: {e}")
    return ("Killed: " + ", ".join(killed)) if killed else f"No process \"{target}\""


# ---------------------------------------------------------------- system ---

def system_info() -> dict:
    vm = psutil.virtual_memory()
    info = {
        "hostname": socket.gethostname(),
        "user": os.environ.get("USERNAME"),
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "cpu_cores": psutil.cpu_count(),
        "ram_used_gb": round(vm.used / 1e9, 1),
        "ram_total_gb": round(vm.total / 1e9, 1),
        "ram_percent": vm.percent,
        "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1),
        "disks": [],
        "screens": [{"w": m["width"], "h": m["height"], "left": m["left"], "top": m["top"]} for m in monitors()[1:]],
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    for part in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(part.mountpoint)
            info["disks"].append({"disk": part.mountpoint, "free_gb": round(u.free / 1e9), "total_gb": round(u.total / 1e9)})
        except Exception:
            pass
    bat = psutil.sensors_battery()
    if bat:
        info["battery"] = {"percent": bat.percent, "plugged": bat.power_plugged}
    if shutil.which("nvidia-smi"):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                                "--format=csv,noheader"], capture_output=True, text=True, timeout=5,
                               creationflags=CREATE_NO_WINDOW)
            info["gpu"] = r.stdout.strip()
        except Exception:
            pass
    return info


def _volume_endpoint():
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):
        return dev.EndpointVolume
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return ctypes.cast(iface, ctypes.POINTER(IAudioEndpointVolume))


def volume(action: str, level: int | None = None) -> str:
    import comtypes
    comtypes.CoInitialize()
    try:
        ep = _volume_endpoint()
        if action == "set" and level is not None:
            ep.SetMasterVolumeLevelScalar(max(0, min(100, level)) / 100, None)
        elif action == "up":
            ep.SetMasterVolumeLevelScalar(min(1.0, ep.GetMasterVolumeLevelScalar() + (level or 10) / 100), None)
        elif action == "down":
            ep.SetMasterVolumeLevelScalar(max(0.0, ep.GetMasterVolumeLevelScalar() - (level or 10) / 100), None)
        elif action == "mute":
            ep.SetMute(1, None)
        elif action == "unmute":
            ep.SetMute(0, None)
        elif action == "toggle_mute":
            ep.SetMute(0 if ep.GetMute() else 1, None)
        cur = round(ep.GetMasterVolumeLevelScalar() * 100)
        return f"Volume: {cur}%" + (" (muted)" if ep.GetMute() else "")
    except Exception as e:
        # fallback: media keys
        key = {"up": "volumeup", "down": "volumedown", "mute": "volumemute", "toggle_mute": "volumemute"}.get(action)
        if key:
            pyautogui.press(key, presses=5 if action in ("up", "down") else 1)
            return f"Volume adjusted with media keys ({action})"
        return f"Volume error: {e}"
    finally:
        comtypes.CoUninitialize()


def media(action: str) -> str:
    key = {"play_pause": "playpause", "next": "nexttrack", "previous": "prevtrack", "stop": "stop"}.get(action)
    if not key:
        return f"Unknown media action: {action}"
    pyautogui.press(key)
    return f"Media: {action}"


def clipboard(action: str, text: str = "") -> str:
    if action == "get":
        return pyperclip.paste()[:20000] or "(clipboard empty)"
    pyperclip.copy(text)
    return f"Clipboard set ({len(text)} characters)"


def speak(text: str) -> str:
    env = dict(os.environ, JARVIS_SAY=text)
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.Speak($env:JARVIS_SAY)")
    subprocess.Popen(["powershell.exe", "-NoProfile", "-Command", ps], env=env, creationflags=CREATE_NO_WINDOW)
    return "Message spoken on the PC speakers"


def power(action: str) -> str:
    if action == "lock":
        user32.LockWorkStation()
        return "PC locked (note: I can no longer see the screen until it is unlocked)"
    cmds = {
        "shutdown": ["shutdown", "/s", "/t", "60"],
        "restart": ["shutdown", "/r", "/t", "60"],
        "logoff": ["shutdown", "/l"],
        "cancel": ["shutdown", "/a"],
    }
    if action == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return "Going to sleep…"
    if action in cmds:
        subprocess.run(cmds[action], creationflags=CREATE_NO_WINDOW)
        return {"shutdown": "Shutting down in 60 s (power cancel to abort)",
                "restart": "Restarting in 60 s (power cancel to abort)",
                "logoff": "Signing out…", "cancel": "Shutdown/restart cancelled"}[action]
    return f"Unknown action: {action}"


# ----------------------------------------------------------------- files ---

def list_dir(path: str) -> list[dict]:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    out = []
    for c in sorted(p.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))[:300]:
        try:
            st = c.stat()
            out.append({"name": c.name, "dir": c.is_dir(), "size_kb": None if c.is_dir() else round(st.st_size / 1024),
                        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))})
        except Exception:
            out.append({"name": c.name})
    return out


def read_text(path: str, max_chars: int = 30000) -> str:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    data = p.read_text(encoding="utf-8", errors="replace")
    return data[:max_chars] + ("\n…(truncated)" if len(data) > max_chars else "")


def write_text(path: str, content: str, append: bool = False) -> str:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a" if append else "w", encoding="utf-8") as f:
        f.write(content)
    return f"Wrote {len(content)} characters to {p}"


def image_file_for_model(path: str, max_side: int = 1568) -> tuple[bytes, str]:
    img = Image.open(path)
    img = img.convert("RGB")
    s = min(1.0, max_side / max(img.size))
    if s < 1:
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue(), "image/jpeg"
