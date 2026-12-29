"""Finished sessions the web saw live on MQTT that Node-RED has not saved to PostgreSQL yet.

Node-RED writes scale_data in 5-minute batches per scale, so a "success" reaches PostgreSQL up to
5 minutes after the scale finished. To show a finished session right away, the web keeps the ones it
saw itself for a while and lists them until the same "success" row appears in PostgreSQL
(same scale, received within MATCH_S seconds, same final weight). Rows are marked "pending".
"""

import threading
from datetime import datetime, timedelta

KEEP_S = 15 * 60     # forget after 15 min (Node-RED saves within 5 min; longer = it was not saved)
MATCH_S = 120        # the web and Node-RED receive the same message within a few seconds


class RecentSessions:
    def __init__(self):
        self._lock = threading.Lock()
        self._rows: list[dict] = []

    def add(self, result: dict) -> None:
        """Called from the MQTT thread with StateStore.update()'s result for a "success"."""
        now = datetime.now().astimezone()
        row = {
            "id": None,
            "serial_number": result["serial_number"],
            "user_id": result.get("user_id"),
            "start_weight": result.get("start_weight"),
            "final_weight": result.get("final_weight"),
            "dispensed": result.get("dispensed"),
            "duration_s": result.get("duration_s"),
            "received_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "_t": now,
            "pending": True,
        }
        with self._lock:
            self._rows.append(row)
            self._prune(now)

    def rows(self) -> list[dict]:
        with self._lock:
            self._prune(datetime.now().astimezone())
            return [dict(r) for r in self._rows]

    def _prune(self, now: datetime) -> None:
        self._rows = [r for r in self._rows if (now - r["_t"]).total_seconds() <= KEEP_S]


def _same_weight(a, b) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) < 0.06


def unsaved(rows: list[dict], saved: list[dict]) -> list[dict]:
    """The rows of RecentSessions that have no matching "success" row in PostgreSQL yet."""
    out = []
    for r in rows:
        done = any(
            s["serial_number"] == r["serial_number"]
            and abs((s["received_at"] - r["_t"]).total_seconds()) <= MATCH_S
            and _same_weight(s["current_weight"], r["final_weight"])
            for s in saved
        )
        if not done:
            out.append(r)
    return out


def oldest(rows: list[dict]) -> datetime:
    return min(r["_t"] for r in rows) - timedelta(seconds=MATCH_S)
