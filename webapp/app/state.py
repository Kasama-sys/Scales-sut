"""Live, in-memory state of every scale: the latest MQTT message and a chart window.

Each scale (ESP32) publishes to elex/<serial_number>:
    while dispensing, every second:
        {"serial_number":48213907,"status":"progress","start_weight":1050.0,"current_weight":876.6,"user_id":"6501234"}
    once at the end (STOP pressed or Input reached), then the scale goes to deep sleep:
        {"serial_number":48213907,"status":"success","start_weight":1050.0,"current_weight":550.2,"user_id":"6501234"}

    start_weight   = bag weight read from the load cell when START was pressed (g)
    current_weight = live load-cell reading (g)
    user_id        = who weighed, typed on the scale before START (1-10 digits, sent as text)
    dispensed      = start_weight - current_weight (computed here)

Nothing here is saved to disk: Node-RED saves every message to PostgreSQL (scale_data),
and the web reads finished sessions from there (pgdb.py).
Updated from the MQTT thread and read by the web server, so every access takes the lock.
"""

import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from . import config

STATUSES = ("progress", "success")
USER_ID_RE = re.compile(r"^[0-9]{1,10}$")


def _user_id(x) -> str | None:
    """user_id as text ("6501234"), or None. A JSON number is accepted too (leading zeros are then lost)."""
    if isinstance(x, bool) or x is None:
        return None
    s = str(x).strip()
    return s if USER_ID_RE.match(s) else None


def _num(x) -> float | None:
    """Number from the JSON, or None (null, missing or not a number)."""
    if isinstance(x, bool) or x is None:
        return None
    try:
        return round(float(x), 1)
    except (TypeError, ValueError):
        return None


@dataclass
class DeviceState:
    serial_number: str                 # 8-digit serial number as text, e.g. "48213907"
    status: str | None = None          # "progress" / "success"
    start_weight: float | None = None
    current_weight: float | None = None
    user_id: str | None = None
    session_started: float | None = None   # time of the first "progress" of this session
    last_seen: float | None = None
    history: deque = field(default_factory=deque)   # (time, current_weight, dispensed)
    last_online: bool = False          # used to detect online/offline changes
    result_saved: bool = False         # this "success" is already in the database


class StateStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._devices: dict[str, DeviceState] = {}

    def _get(self, serial_number: str) -> DeviceState:
        d = self._devices.get(serial_number)
        if d is None:
            d = self._devices[serial_number] = DeviceState(serial_number)
        return d

    @staticmethod
    def _is_online(d: DeviceState, now: float) -> bool:
        return d.last_seen is not None and now - d.last_seen <= config.OFFLINE_AFTER_S

    @staticmethod
    def _dispensed(d: DeviceState) -> float | None:
        if d.start_weight is None or d.current_weight is None:
            return None
        return round(d.start_weight - d.current_weight, 1)

    # ----- writes -----

    def update(self, serial_number: str, data: dict) -> dict | None:
        """Store one message. Returns a finished session to save, the first time a "success" arrives."""
        now = time.time()
        status = str(data.get("status") or "").lower()
        if status not in STATUSES:
            return None
        with self._lock:
            d = self._get(serial_number)
            if status == "progress" and (d.status != "progress" or d.session_started is None):
                d.session_started = now          # a new session begins
                d.result_saved = False
            d.status = status
            d.start_weight = _num(data.get("start_weight"))
            d.current_weight = _num(data.get("current_weight"))
            d.user_id = _user_id(data.get("user_id"))
            d.last_seen = now

            dispensed = self._dispensed(d)
            d.history.append((now, d.current_weight, dispensed))
            while d.history and now - d.history[0][0] > config.HISTORY_SECONDS:
                d.history.popleft()

            if status != "success" or d.result_saved:
                return None
            d.result_saved = True
            duration = None if d.session_started is None else round(now - d.session_started)
            d.session_started = None
            return {
                "serial_number": serial_number,
                "user_id": d.user_id,
                "start_weight": d.start_weight,
                "final_weight": d.current_weight,
                "dispensed": dispensed,
                "duration_s": duration,
            }

    # ----- reads -----

    def serial_numbers(self) -> list[str]:
        with self._lock:
            return list(self._devices)

    def pop_online_changes(self) -> list[str]:
        """Device ids whose online/offline state changed since the last call."""
        now = time.time()
        changed = []
        with self._lock:
            for d in self._devices.values():
                online = self._is_online(d, now)
                if online != d.last_online:
                    d.last_online = online
                    changed.append(d.serial_number)
        return changed

    def snapshot(self, serial_number: str, include_history: bool = False) -> dict:
        now = time.time()
        with self._lock:
            d = self._devices.get(serial_number)
            out = {
                "serial_number": serial_number,
                "online": bool(d and self._is_online(d, now)),
                "status": d.status if d else None,
                "start_weight": d.start_weight if d else None,
                "current_weight": d.current_weight if d else None,
                "user_id": d.user_id if d else None,
                "dispensed": self._dispensed(d) if d else None,
                "session_started": d.session_started if d else None,
                "last_seen": d.last_seen if d else None,
                "server_time": now,
            }
            if include_history:
                out["history"] = [[round(t, 2), c, v] for t, c, v in d.history] if d else []
        return out
