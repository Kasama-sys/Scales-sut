"""Scale Monitor — FastAPI app.

Pages
    /login            admin login
    /admin            admin dashboard: every scale, live, plus the finished sessions
    /d/<token>        monitor for one scale (the QR code on the scale opens this)

Realtime
    ESP32 (elex/<serial_number>) -> MQTT broker -> MqttBridge -> StateStore -> Hub -> WebSocket -> browser

Storage
    PostgreSQL (pgdb.py, shared with Node-RED): webcard = the scales, scale_data = every message.
        Node-RED writes scale_data every 5 minutes per scale; finished sessions are its "success" rows.
    SQLite app.db (db.py): admin accounts and QR tokens.

The scale itself runs the session (Setup, Start, Stop) and sleeps between sessions. The web only watches.
"""

import asyncio
import csv
import io
import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime

import qrcode
import qrcode.image.svg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from . import config, db, pgdb
from . import recent as recent_mod
from .mqtt_bridge import MqttBridge
from .recent import RecentSessions
from .state import StateStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("dialysis")

STATIC_DIR = config.BASE_DIR / "static"
# React + TypeScript frontend (webapp/frontend). `npm run build` puts the app in frontend/dist.
# If it has not been built yet, the old HTML pages in static/ are served instead.
FRONTEND_DIST = config.BASE_DIR / "frontend" / "dist"
SERIAL_RE = re.compile(r"^[1-9][0-9]{7}$")

store = StateStore()
recent = RecentSessions()     # finished sessions seen live, until Node-RED has saved them (recent.py)

# webcard rows kept in memory, so the 1-per-second live updates do not query PostgreSQL.
# Refreshed from PostgreSQL by GET /api/devices and after every change made here.
cards: dict[str, dict] = {}
pg_ready = False     # tables made + old scales copied (done at start, or later when PostgreSQL comes up)


def remember(card: dict) -> None:
    cards[card["serial_number"]] = {"name": card["name"], "location": card["location"]}


def device_payload(serial: str, include_history: bool = False) -> dict:
    snap = store.snapshot(serial, include_history)
    card = cards.get(serial)
    snap["registered"] = card is not None
    snap["name"] = card["name"] if card else serial
    snap["location"] = card["location"] if card else ""
    return snap


class Hub:
    """Open WebSocket connections: admins see every scale, monitor pages see one."""

    def __init__(self):
        self.admins: set[WebSocket] = set()
        self.watchers: dict[str, set[WebSocket]] = {}

    @staticmethod
    async def _send(ws: WebSocket, data: dict, group: set) -> None:
        try:
            await ws.send_json(data)
        except Exception:
            group.discard(ws)

    async def broadcast(self, serial: str, new_result: bool = False) -> None:
        msg = {"type": "update", "device": device_payload(serial), "new_result": new_result}
        for ws in list(self.admins):
            await self._send(ws, msg, self.admins)
        group = self.watchers.get(serial)
        if group:
            for ws in list(group):
                await self._send(ws, msg, group)


hub = Hub()
bridge: MqttBridge | None = None


async def offline_watcher() -> None:
    """Tell browsers when a scale stops sending data."""
    while True:
        await asyncio.sleep(2)
        for serial in store.pop_online_changes():
            await hub.broadcast(serial)


def start_postgres() -> None:
    """Create the tables, copy the scales from the old SQLite app.db once, and load the cards."""
    global pg_ready
    pgdb.init_schema()
    if not db.get_meta("copied_devices_to_pg"):
        old = db.old_devices()
        for d in old:
            if SERIAL_RE.match(str(d["device_id"])):
                pgdb.import_card(d["device_id"], d["name"], d["location"] or "")
                db.keep_token(d["device_id"], d["token"])     # printed QR codes keep working
        db.set_meta("copied_devices_to_pg", "1")
        if old:
            log.info("Copied %d scale(s) from app.db to PostgreSQL webcard", len(old))
    for c in pgdb.list_cards():
        remember(c)
    pg_ready = True
    log.info("PostgreSQL %s ready, %d scale(s)", pgdb.where(), len(cards))


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bridge
    db.init_db()
    try:
        start_postgres()
    except pgdb.PgUnavailable as e:
        log.error("%s — start PostgreSQL (pg_ctl ... start), the dashboard needs it. Live data still works.", e)
    loop = asyncio.get_running_loop()

    def on_change(serial: str, new_result: bool) -> None:  # runs in the MQTT thread
        loop.call_soon_threadsafe(lambda: asyncio.ensure_future(hub.broadcast(serial, new_result)))

    bridge = MqttBridge(store, on_change, on_new_card=remember, on_session=recent.add)
    bridge.known.update(cards)
    bridge.start()
    watcher = asyncio.create_task(offline_watcher())
    if config.SECRET_KEY == "dev-secret-change-me":
        log.warning("SECRET_KEY is the default value — set it in .env before real use")
    log.info("QR links will point to %s", config.PUBLIC_BASE_URL)
    yield
    watcher.cancel()
    bridge.stop()


app = FastAPI(title="Scale Monitor", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY, same_site="lax", max_age=8 * 3600)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.exception_handler(pgdb.PgUnavailable)
def pg_down(request: Request, exc: pgdb.PgUnavailable):
    return JSONResponse(status_code=503, content={
        "detail": f"PostgreSQL ({pgdb.where()}) is not running — start it with pg_ctl, then reload the page."})


def page(old_html: str) -> FileResponse:
    """The React app (one index.html for every page), or the old static page if not built."""
    index = FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return FileResponse(STATIC_DIR / old_html)


# ---------- auth helpers ----------

def is_admin(conn: Request | WebSocket) -> bool:
    user = conn.session.get("user")
    return bool(user and user.get("role") == "admin")


def require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(status_code=401, detail="Login required")


def serial_by_token_or_404(token: str) -> str:
    serial = db.serial_for_token(token)
    if not serial:
        raise HTTPException(status_code=404, detail="Unknown scale")
    return serial


def check_serial(serial: str) -> str:
    if not SERIAL_RE.match(serial):
        raise HTTPException(status_code=422, detail="Serial number: 8 digits, not starting with 0")
    return serial


# ---------- pages ----------

@app.get("/", include_in_schema=False)
def index(request: Request):
    return RedirectResponse("/admin" if is_admin(request) else "/login")


@app.get("/login", include_in_schema=False)
def login_page(request: Request):
    if is_admin(request):
        return RedirectResponse("/admin")
    return page("login.html")


@app.get("/admin", include_in_schema=False)
def admin_page(request: Request):
    if not is_admin(request):
        return RedirectResponse("/login")
    return page("admin.html")


@app.get("/d/{token}", include_in_schema=False)
def monitor_page(token: str):
    serial_by_token_or_404(token)
    return page("monitor.html")


# ---------- auth API ----------

class LoginIn(BaseModel):
    username: str
    password: str


@app.post("/api/login")
def api_login(body: LoginIn, request: Request):
    user = db.check_login(body.username, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Wrong username or password")
    request.session["user"] = user
    return {"ok": True, "user": user}


@app.get("/api/me", dependencies=[Depends(require_admin)])
def api_me(request: Request):
    """The signed-in account (shown in the top bar, e.g. "Admin / Beam")."""
    return request.session.get("user")


@app.post("/api/logout")
def api_logout(request: Request):
    request.session.clear()
    return {"ok": True}


# ---------- admin API: scales (PostgreSQL webcard) ----------

class CardIn(BaseModel):
    serial_number: str = Field(min_length=8, max_length=8)
    name: str = Field(min_length=1, max_length=64)
    location: str = Field(default="", max_length=64)


class CardEdit(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    location: str = Field(default="", max_length=64)


class ResultFilter(BaseModel):
    """Query string of /api/results and /api/results.csv (every field optional)."""
    serial_number: str | None = None
    user_id: str | None = None
    time_from: str | None = None   # 'YYYY-MM-DDTHH:MM' (datetime-local) or 'YYYY-MM-DD HH:MM'
    time_to: str | None = None


def result_filter(serial_number: str | None = None, user_id: str | None = None,
                  time_from: str | None = Query(None, alias="from"),
                  time_to: str | None = Query(None, alias="to")) -> ResultFilter:
    clean = lambda s: (s or "").strip() or None
    return ResultFilter(serial_number=clean(serial_number), user_id=clean(user_id),
                        time_from=clean(time_from), time_to=clean(time_to))


@app.get("/api/devices", dependencies=[Depends(require_admin)])
def api_devices():
    if not pg_ready:                 # PostgreSQL was not running when the app started
        start_postgres()
        if bridge:
            bridge.known.update(cards)
    devices = []
    listed = pgdb.list_cards()
    cards.clear()
    for c in listed:
        remember(c)
    for c in listed:
        p = device_payload(c["serial_number"])
        p["rows"] = c["rows"]
        p["token"] = db.token_for(c["serial_number"])
        p["qr_url"] = f"{config.PUBLIC_BASE_URL}/d/{p['token']}"
        devices.append(p)
    return {
        "devices": devices,
        "mqtt_connected": bool(bridge and bridge.connected),
        "mqtt_broker": f"{config.MQTT_HOST}:{config.MQTT_PORT}",
        "mqtt_topic": config.MQTT_TOPIC,
        "sessions_today": pgdb.count_sessions_today() + sum(
            1 for r in unsaved_sessions() if r["received_at"][:10] == datetime.now().strftime("%Y-%m-%d")),
    }


@app.post("/api/devices", dependencies=[Depends(require_admin)])
async def api_add_device(body: CardIn):
    """Add a scale before it sends anything (a scale that sends data is added automatically)."""
    serial = check_serial(body.serial_number.strip())
    card = pgdb.save_card(serial, body.name.strip(), body.location.strip())
    remember(card)
    if bridge:
        bridge.known.add(serial)
    await hub.broadcast(serial)
    return card


@app.patch("/api/devices/{serial}", dependencies=[Depends(require_admin)])
async def api_edit_device(serial: str, body: CardEdit):
    """Edit a scale's name and location (the edit button on its card)."""
    card = pgdb.update_card(check_serial(serial), body.name.strip(), body.location.strip())
    if not card:
        raise HTTPException(status_code=404, detail="Unknown scale")
    remember(card)
    await hub.broadcast(serial)
    return card


@app.get("/api/devices/{serial}/live", dependencies=[Depends(require_admin)])
def api_device_live(serial: str):
    """Live snapshot + 5-minute chart window + last sessions, for the monitor pop-up on the dashboard."""
    if check_serial(serial) not in cards:
        raise HTTPException(status_code=404, detail="Unknown scale")
    data = device_payload(serial, include_history=True)
    data["results"] = sessions(serial, limit=10)
    return data


@app.delete("/api/devices/{serial}", dependencies=[Depends(require_admin)])
def api_delete_device(serial: str):
    """Delete the scale from webcard together with all its rows in scale_data, and its QR code."""
    rows = pgdb.delete_card(check_serial(serial))
    if rows is None:
        raise HTTPException(status_code=404, detail="Unknown scale")
    cards.pop(serial, None)
    db.delete_token(serial)
    if bridge:
        bridge.known.discard(serial)      # if it sends again it is added again
    return {"ok": True, "deleted_rows": rows}


@app.get("/api/devices/{serial}/qr.svg", dependencies=[Depends(require_admin)])
def api_device_qr(serial: str):
    if check_serial(serial) not in cards:
        raise HTTPException(status_code=404, detail="Unknown scale")
    url = f"{config.PUBLIC_BASE_URL}/d/{db.token_for(serial)}"
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=12, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


# ---------- admin API: finished sessions (PostgreSQL scale_data, status = success) ----------

def unsaved_sessions() -> list[dict]:
    """Sessions the web saw finish that are not in PostgreSQL yet (Node-RED saves within 5 minutes)."""
    rows = recent.rows()
    if not rows:
        return []
    return recent_mod.unsaved(rows, pgdb.recent_successes(recent_mod.oldest(rows)))


def sessions(serial: str | None = None, user_id: str | None = None,
             time_from: str | None = None, time_to: str | None = None, limit: int = 50) -> list[dict]:
    """Finished sessions from PostgreSQL plus the ones that finished but are not saved yet ("pending")."""
    rows = pgdb.list_sessions(serial, user_id, time_from, time_to, limit)
    t_from, t_to = pgdb._parse_local(time_from), pgdb._parse_local(time_to, end_of=True)
    extra = []
    for r in unsaved_sessions():
        if (serial and r["serial_number"] != serial) or (user_id and r["user_id"] != user_id) \
                or (t_from and r["_t"] < t_from) or (t_to and r["_t"] > t_to):
            continue
        card = cards.get(r["serial_number"])
        r["name"] = card["name"] if card else r["serial_number"]
        r["location"] = card["location"] if card else ""
        extra.append(r)
    merged = sorted(rows + extra, key=lambda r: r["_t"], reverse=True)[:limit]
    for r in merged:
        r.pop("_t", None)
        r.setdefault("pending", False)
    return merged


def _results(f: ResultFilter, limit: int) -> list[dict]:
    try:
        return sessions(f.serial_number, f.user_id, f.time_from, f.time_to, limit)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/results", dependencies=[Depends(require_admin)])
def api_results(limit: int = 200, f: ResultFilter = Depends(result_filter)):
    """Finished sessions, newest first.  ?serial_number=&user_id=&from=&to=  (from/to: 2026-12-13T09:00)"""
    return _results(f, max(1, min(limit, 1000)))


@app.get("/api/results.csv", dependencies=[Depends(require_admin)])
def api_results_csv(f: ResultFilter = Depends(result_filter)):
    """The finished sessions as a CSV file (opens in Excel), with the same filters as /api/results."""
    rows = _results(f, 1_000_000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["received_at", "serial_number", "name", "location", "user_id",
                "start_weight_g", "final_weight_g", "dispensed_g", "duration_s"])
    for r in rows:
        w.writerow([r["received_at"], r["serial_number"], r["name"], r["location"], r["user_id"] or "",
                    r["start_weight"], r["final_weight"], r["dispensed"], r["duration_s"]])
    # file name tells which filter was used, e.g. results_90000001_user6501234_20261213-0900_20261213-1000.csv
    parts = ["results"]
    if f.serial_number:
        parts.append(re.sub(r"[^0-9]", "", f.serial_number))
    if f.user_id:
        parts.append("user" + re.sub(r"[^0-9]", "", f.user_id))
    for t in (f.time_from, f.time_to):
        if t:
            parts.append(re.sub(r"[^0-9]", "", t)[:8] + "-" + re.sub(r"[^0-9]", "", t)[8:12])
    name = "_".join(parts) + ".csv"
    # utf-8-sig so Excel shows Thai names correctly
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- monitor (QR) API: no login, the token in the link is the key ----------

@app.get("/api/d/{token}")
def api_monitor(token: str):
    serial = serial_by_token_or_404(token)
    if serial not in cards and not pgdb.get_card(serial):
        raise HTTPException(status_code=404, detail="Unknown scale")
    data = device_payload(serial, include_history=True)
    data["results"] = sessions(serial, limit=10)
    return data


@app.get("/api/d/{token}/results")
def api_monitor_results(token: str):
    return sessions(serial_by_token_or_404(token), limit=10)


# ---------- WebSockets ----------

async def _hold_open(ws: WebSocket) -> None:
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass


@app.websocket("/ws/admin")
async def ws_admin(ws: WebSocket):
    if not is_admin(ws):
        await ws.close(code=4401)
        return
    await ws.accept()
    hub.admins.add(ws)
    try:
        await _hold_open(ws)
    finally:
        hub.admins.discard(ws)


@app.websocket("/ws/d/{token}")
async def ws_monitor(ws: WebSocket, token: str):
    serial = db.serial_for_token(token)
    if not serial:
        await ws.close(code=4404)
        return
    await ws.accept()
    group = hub.watchers.setdefault(serial, set())
    group.add(ws)
    try:
        await _hold_open(ws)
    finally:
        group.discard(ws)
