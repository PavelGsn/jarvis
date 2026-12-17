"""Jarvis web server: API + mobile dashboard.

Written directly on Starlette (no FastAPI/pydantic) to keep the memory footprint minimal.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import mimetypes
import re
import socket
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import pc
from .agent import CC_TOOLS, Agent, find_claude
from .config import CONFIG_PATH, ROOT, SHOTS, UPLOADS, load_config, save_config
from .tools import DOWNLOADS

WEB = ROOT / "web"
COOKIE = "jarvis_session"

cfg = load_config()
agent: Agent | None = None
_login_fails: dict[str, list[float]] = {}
routes: list = []


def route(path: str, methods: tuple[str, ...] = ("GET",)):
    """Small decorator: a returned dict becomes a JSON response."""
    def deco(fn):
        async def endpoint(request: Request):
            r = await fn(request)
            return JSONResponse(r) if isinstance(r, (dict, list)) else r
        routes.append(Route(path, endpoint, methods=list(methods)))
        return fn
    return deco


def _sign(value: str) -> str:
    return hmac.new(cfg["session_secret"].encode(), value.encode(), hashlib.sha256).hexdigest()


def _make_token() -> str:
    # the password hash is included: changing the password invalidates every session
    pw = hashlib.sha256(cfg["password"].encode()).hexdigest()[:16]
    payload = f"{int(time.time())}.{pw}"
    return payload + "." + _sign(payload)


def _valid(token: str | None) -> bool:
    if not token or token.count(".") != 2:
        return False
    ts, pw, sig = token.split(".")
    if not hmac.compare_digest(sig, _sign(f"{ts}.{pw}")):
        return False
    return hmac.compare_digest(pw, hashlib.sha256(cfg["password"].encode()).hexdigest()[:16])


def _set_session_cookie(resp: Response, request: Request) -> None:
    secure = request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    resp.set_cookie(COOKIE, _make_token(), max_age=3600 * 24 * 365, httponly=True, samesite="strict", secure=secure)


PUBLIC = {"/", "/api/login", "/manifest.webmanifest", "/sw.js"}


async def auth_mw(request: Request, call_next):
    path = request.url.path
    if path.startswith("/internal/"):
        # MCP relay started by Claude Code on this PC: internal token + direct local connection only
        local = request.client and request.client.host == "127.0.0.1" and "x-forwarded-for" not in request.headers
        tok = request.headers.get("x-jarvis-internal", "")
        if not (local and agent and hmac.compare_digest(tok, agent.internal_token)):
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return await call_next(request)
    if path in PUBLIC or path.startswith("/static/"):
        resp = await call_next(request)
    elif not _valid(request.cookies.get(COOKIE)):
        return JSONResponse({"error": "auth"}, status_code=401)
    else:
        resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


async def _json(request: Request) -> dict:
    try:
        b = await request.json()
        return b if isinstance(b, dict) else {}
    except Exception:
        return {}


def _int(request: Request, name: str, default: int) -> int:
    try:
        return int(request.query_params.get(name, default))
    except ValueError:
        return default


# ------------------------------------------------------------- pages ---

@route("/")
async def index(request):
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@route("/manifest.webmanifest")
async def manifest(request):
    return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")


@route("/sw.js")
async def sw(request):
    return FileResponse(WEB / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


# -------------------------------------------------------------- auth ---

@route("/api/login", ("POST",))
async def login(request):
    ip = request.client.host if request.client else "?"
    now = time.time()
    fails = [t for t in _login_fails.get(ip, []) if now - t < 600]
    if len(fails) >= 8:
        raise HTTPException(429, "Too many attempts, wait 10 minutes.")
    body = await _json(request)
    if not hmac.compare_digest(str(body.get("password", "")).encode(), cfg["password"].encode()):
        fails.append(now)
        _login_fails[ip] = fails
        await asyncio.sleep(1)
        raise HTTPException(401, "Wrong password")
    _login_fails.pop(ip, None)
    resp = JSONResponse({"ok": True})
    _set_session_cookie(resp, request)
    return resp


@route("/api/logout", ("POST",))
async def logout(request):
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE)
    return resp


# -------------------------------------------------------- MCP relay ---

@route("/internal/tools")
async def internal_tools(request):
    return {"tools": CC_TOOLS}


@route("/internal/tool", ("POST",))
async def internal_tool(request):
    b = await _json(request)
    return await agent.internal_tool(str(b.get("name")), b.get("args") or {})


# -------------------------------------------------------------- chat ---

@route("/api/state")
async def state(request):
    ready = bool(cfg.get("claude_path") or find_claude()) if agent.backend == "claude_code" \
        else bool(cfg.get("anthropic_api_key"))
    return {
        "running": agent.running,
        "events": agent.events[-400:],
        "seq": agent.seq,
        "backend": agent.backend,
        "has_key": ready,
        "model": cfg.get("model"),
        "effort": cfg.get("effort"),
        "hostname": socket.gethostname(),
        "usage": agent.usage,
        "desktop": DESKTOP["name"],
    }


# Windows desktop on screen: "Default", "Screen-saver" or "Winlogon" (locked / UAC).
# Not stored in the chat event log: sent separately on the SSE stream when it changes.
DESKTOP = {"name": "Default"}


async def _watch_desktop():
    while True:
        try:
            DESKTOP["name"] = await asyncio.to_thread(pc.current_desktop)
        except Exception:
            pass
        await asyncio.sleep(1.5)


@route("/api/events")
async def events(request):
    after = _int(request, "after", 0)

    async def gen():
        last = after
        desk = None
        quiet = 0.0
        yield "retry: 2000\n\n"
        while True:
            if await request.is_disconnected():
                break
            if DESKTOP["name"] != desk:
                desk = DESKTOP["name"]
                yield f"data: {json.dumps({'type': 'desktop', 'name': desk})}\n\n"
            evs = await agent.wait_events(last, timeout=1.5)
            if not evs:
                quiet += 1.5
                if quiet >= 15:
                    quiet = 0.0
                    yield ": ping\n\n"
                continue
            quiet = 0.0
            for e in evs:
                last = e["seq"]
                yield f"id: {e['seq']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@route("/api/chat", ("POST",))
async def chat(request):
    body = await _json(request)
    text = str(body.get("text", "")).strip()
    atts = []
    for a in body.get("attachments") or []:
        p = UPLOADS / Path(str(a.get("file", ""))).name
        if p.is_file():
            atts.append({"name": a.get("name") or p.name, "path": str(p), "is_image": _is_image(p),
                         "src": f"/api/uploads/{p.name}"})
    if not text and not atts:
        raise HTTPException(400, "Empty message")
    if not agent.submit(text, atts):
        raise HTTPException(409, "Jarvis is already working (press Stop).")
    return {"ok": True}


@route("/api/stop", ("POST",))
async def stop(request):
    return {"stopped": agent.cancel()}


@route("/api/reset", ("POST",))
async def reset(request):
    agent.new_conversation()
    return {"ok": True}


# -------------------------------------------------------------- files ---

def _is_image(p: Path) -> bool:
    return p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic")


@route("/api/upload", ("POST",))
async def upload(request):
    form = await request.form(max_files=1)
    file = form.get("file")
    if file is None or not hasattr(file, "read"):
        raise HTTPException(400, "No file")
    safe = re.sub(r"[^\w.\- ]", "_", file.filename or "file")[-80:]
    name = time.strftime("%Y%m%d-%H%M%S") + "_" + safe
    dest = UPLOADS / name
    size = 0
    try:
        with open(dest, "wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 500 * 1024 * 1024:
                    raise HTTPException(413, "File too large (500 MB max)")
                f.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    finally:
        await form.close()
    return {"file": name, "name": file.filename, "size": size, "is_image": _is_image(dest)}


@route("/api/shots/{name}")
async def shot(request):
    p = SHOTS / Path(request.path_params["name"]).name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/jpeg")


@route("/api/uploads/{name}")
async def uploaded(request):
    p = UPLOADS / Path(request.path_params["name"]).name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type=mimetypes.guess_type(p.name)[0] or "application/octet-stream")


@route("/api/download/{did}")
async def download(request):
    p = DOWNLOADS.get(request.path_params["did"])
    if not p or not Path(p).is_file():
        raise HTTPException(404, "Link expired (Jarvis restarted?)")
    return FileResponse(p, filename=Path(p).name)


# ---------------------------------------------------- direct control ---

@route("/api/screen")
async def screen(request):
    monitor, w, q = _int(request, "monitor", 1), _int(request, "w", 1280), _int(request, "q", 60)
    data, desk = await asyncio.to_thread(pc.live_jpeg_with_desktop, monitor, max(320, min(w, 3840)), max(20, min(q, 95)))
    DESKTOP["name"] = desk
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Desktop": desk})


@route("/api/input", ("POST",))
async def direct_input(request):
    """Manual control from the live screen view (coordinates as 0..1 ratios)."""
    b = await _json(request)
    kind = b.get("type")
    mon = int(b.get("monitor", 1))

    def run():
        if kind in ("click", "double_click", "right_click", "move", "scroll_up", "scroll_down"):
            x, y = pc.ratio_to_real(float(b["x"]), float(b["y"]), mon)
            return pc.mouse(kind, x, y, amount=int(b.get("amount", 3)), real_coords=True)
        if kind == "drag":
            x, y = pc.ratio_to_real(float(b["x"]), float(b["y"]), mon)
            x2, y2 = pc.ratio_to_real(float(b["to_x"]), float(b["to_y"]), mon)
            return pc.mouse("drag", x, y, x2, y2, real_coords=True)
        if kind == "text":
            return pc.type_text(str(b.get("text", "")))
        if kind == "keys":
            return pc.press_keys(str(b.get("keys", "")))
        return "unknown type"

    return {"result": await asyncio.to_thread(run)}


QUICK = {
    "lock": lambda: pc.power("lock"),
    "vol_up": lambda: pc.volume("up", 10),
    "vol_down": lambda: pc.volume("down", 10),
    "mute": lambda: pc.volume("toggle_mute"),
    "play_pause": lambda: pc.media("play_pause"),
    "next": lambda: pc.media("next"),
    "previous": lambda: pc.media("previous"),
    "desktop": lambda: pc.press_keys("win+d"),
}


@route("/api/quick/{action}", ("POST",))
async def quick(request):
    action = request.path_params["action"]
    if action == "screenshot":
        s = await asyncio.to_thread(pc.screenshot, 1, cfg.get("screenshot_max_width", 1568), False)
        agent.emit({"type": "image", "src": f"/api/shots/{s['file']}", "quick": True})
        return {"ok": True}
    if action == "status":
        return await asyncio.to_thread(pc.system_info)
    fn = QUICK.get(action)
    if not fn:
        raise HTTPException(404)
    return {"result": await asyncio.to_thread(fn)}


# ------------------------------------------------------------ settings ---

@route("/api/settings")
async def get_settings(request):
    k = cfg.get("anthropic_api_key") or ""
    return {"backend": agent.backend, "model": cfg.get("model") or "", "effort": cfg.get("effort"),
            "api_key_hint": (k[:10] + "…" + k[-4:]) if k else ""}


@route("/api/settings", ("POST",))
async def set_settings(request):
    b = await _json(request)
    stored = load_config()
    if b.get("api_key"):
        stored["anthropic_api_key"] = cfg["anthropic_api_key"] = b["api_key"].strip()
        agent.reset_client()
    if b.get("backend") in ("claude_code", "api") and b["backend"] != agent.backend:
        if agent.running:
            raise HTTPException(409, "Wait until Jarvis is done (or press Stop).")
        stored["backend"] = cfg["backend"] = b["backend"]
        agent.new_conversation()
        agent.reset_client()
    if "model" in b:
        stored["model"] = cfg["model"] = str(b["model"] or "").strip()
    if b.get("effort") in ("low", "medium", "high", "xhigh", "max"):
        stored["effort"] = cfg["effort"] = b["effort"]
    if b.get("new_password"):
        if len(b["new_password"]) < 8:
            raise HTTPException(400, "8 characters minimum")
        stored["password"] = cfg["password"] = b["new_password"]
    # don't write to the file a key that only came from the environment variable
    if not b.get("api_key") and not _config_raw().get("anthropic_api_key"):
        stored["anthropic_api_key"] = ""
    save_config(stored)
    resp = JSONResponse({"ok": True})
    if b.get("new_password"):
        _set_session_cookie(resp, request)
    return resp


def _config_raw() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------- app ---

@contextlib.asynccontextmanager
async def lifespan(_app):
    global agent
    agent = Agent(cfg)
    asyncio.get_running_loop().run_in_executor(None, pc.installed_apps)  # preload the app list
    watcher = asyncio.create_task(_watch_desktop())
    yield
    watcher.cancel()
    agent.cancel()


app = Starlette(
    routes=routes + [Mount("/static", app=StaticFiles(directory=WEB), name="static")],
    middleware=[Middleware(BaseHTTPMiddleware, dispatch=auth_mw)],
    exception_handlers={HTTPException: http_error},
    lifespan=lifespan,
)
