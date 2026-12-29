"""PostgreSQL: the two tables shared with Node-RED (see ../node-red/schema.sql).

    webcard     one row per scale: serial_number, name, location   (the cards on the dashboard)
    scale_data  one row per MQTT message, written by Node-RED every 5 minutes per scale

The web app reads and edits webcard, and reads finished sessions (status = 'success') from scale_data.
Live values do not come from here: they come straight from MQTT (state.py).
"""

import logging
from contextlib import contextmanager
from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from . import config

log = logging.getLogger("dialysis.pg")

# Same tables as node-red/schema.sql (whoever starts first creates them).
SCHEMA = """
CREATE TABLE IF NOT EXISTS webcard (
    serial_number  BIGINT PRIMARY KEY,
    name           TEXT   NOT NULL,
    location       TEXT   NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS scale_data (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    serial_number   BIGINT      NOT NULL REFERENCES webcard (serial_number),
    user_id         TEXT,
    received_at     TIMESTAMPTZ NOT NULL,
    saved_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    status          TEXT        NOT NULL CHECK (status IN ('progress', 'success')),
    start_weight    REAL,
    current_weight  REAL,
    dispensed       REAL
);
CREATE INDEX IF NOT EXISTS scale_data_serial_time ON scale_data (serial_number, received_at);
CREATE INDEX IF NOT EXISTS scale_data_success_time ON scale_data (received_at) WHERE status = 'success';
"""


class PgUnavailable(RuntimeError):
    """PostgreSQL is not running / not reachable."""


def where() -> str:
    return f"{config.PG_HOST}:{config.PG_PORT}/{config.PG_DATABASE}"


@contextmanager
def connect():
    try:
        conn = psycopg.connect(
            host=config.PG_HOST, port=config.PG_PORT, user=config.PG_USER,
            password=config.PG_PASSWORD, dbname=config.PG_DATABASE,
            connect_timeout=3, row_factory=dict_row,
        )
    except psycopg.OperationalError as e:
        raise PgUnavailable(f"PostgreSQL {where()} is not reachable: {str(e).strip().splitlines()[0]}") from e
    try:
        with conn:            # commit on success, rollback on error
            yield conn
    finally:
        conn.close()


def init_schema() -> None:
    with connect() as c:
        c.execute(SCHEMA)


# ---------- time helpers (the database stores timestamptz; the web shows local time) ----------

def _local_text(t: datetime | None) -> str | None:
    return t.astimezone().strftime("%Y-%m-%d %H:%M:%S") if t else None


def _parse_local(t: str | None, end_of: bool = False) -> datetime | None:
    """'2026-12-13T09:00' / '2026-12-13 09:00' / '2026-12-13' (this PC's local time) -> aware datetime.
    end_of=True makes a 'to' value include that whole minute / day."""
    if not t:
        return None
    s = t.strip().replace("T", " ")
    try:
        if len(s) == 10:
            d = datetime.strptime(s, "%Y-%m-%d")
            if end_of:
                d = d.replace(hour=23, minute=59, second=59, microsecond=999999)
        elif len(s) == 16:
            d = datetime.strptime(s, "%Y-%m-%d %H:%M")
            if end_of:
                d = d.replace(second=59, microsecond=999999)
        else:
            d = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"Bad date/time: {t!r} (use YYYY-MM-DDTHH:MM)")
    return d.astimezone()      # naive = local time of this PC


# ---------- webcard ----------

def _card(row: dict) -> dict:
    return {"serial_number": str(row["serial_number"]), "name": row["name"], "location": row["location"],
            "rows": row.get("rows")}


def list_cards() -> list[dict]:
    """Every scale, with how many rows it has in scale_data."""
    with connect() as c:
        rows = c.execute(
            "SELECT w.serial_number, w.name, w.location, COALESCE(n.rows, 0) AS rows FROM webcard w "
            "LEFT JOIN (SELECT serial_number, count(*) AS rows FROM scale_data GROUP BY serial_number) n "
            "USING (serial_number) ORDER BY w.serial_number"
        ).fetchall()
    return [_card(r) for r in rows]


def get_card(serial: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT serial_number, name, location FROM webcard WHERE serial_number = %s",
                        (int(serial),)).fetchone()
    return _card(row) if row else None


def ensure_card(serial: str) -> dict:
    """Add a scale that sends data but is not in webcard yet (name = its serial number)."""
    with connect() as c:
        c.execute("INSERT INTO webcard (serial_number, name) VALUES (%s, %s) ON CONFLICT (serial_number) DO NOTHING",
                  (int(serial), str(serial)))
        row = c.execute("SELECT serial_number, name, location FROM webcard WHERE serial_number = %s",
                        (int(serial),)).fetchone()
    return _card(row)


def save_card(serial: str, name: str, location: str) -> dict:
    """Add a scale, or change the name/location of one that is already there."""
    with connect() as c:
        row = c.execute(
            "INSERT INTO webcard (serial_number, name, location) VALUES (%s, %s, %s) "
            "ON CONFLICT (serial_number) DO UPDATE SET name = EXCLUDED.name, location = EXCLUDED.location "
            "RETURNING serial_number, name, location",
            (int(serial), name, location),
        ).fetchone()
    return _card(row)


def update_card(serial: str, name: str, location: str) -> dict | None:
    with connect() as c:
        row = c.execute(
            "UPDATE webcard SET name = %s, location = %s WHERE serial_number = %s RETURNING serial_number, name, location",
            (name, location, int(serial)),
        ).fetchone()
    return _card(row) if row else None


def delete_card(serial: str) -> int | None:
    """Delete a scale and all its rows in scale_data. Returns the number of data rows deleted (None = unknown scale)."""
    with connect() as c:
        n = c.execute("DELETE FROM scale_data WHERE serial_number = %s", (int(serial),)).rowcount
        gone = c.execute("DELETE FROM webcard WHERE serial_number = %s", (int(serial),)).rowcount
    return n if gone else None


def import_card(serial: str, name: str, location: str) -> None:
    """One-time copy of a scale registered in the old SQLite app.db. Never overwrites a name set here."""
    with connect() as c:
        c.execute(
            "INSERT INTO webcard (serial_number, name, location) VALUES (%s, %s, %s) "
            "ON CONFLICT (serial_number) DO UPDATE SET name = EXCLUDED.name, location = EXCLUDED.location "
            "WHERE webcard.name = webcard.serial_number::text",
            (int(serial), name, location),
        )


# ---------- finished sessions (status = 'success' in scale_data) ----------

# started_at = first "progress" of the same scale after its previous "success" (for the duration)
_SESSIONS_SQL = """
WITH s AS (
    SELECT d.id, d.serial_number, d.user_id, d.received_at, d.start_weight, d.current_weight, d.dispensed,
           LAG(d.received_at) OVER (PARTITION BY d.serial_number ORDER BY d.received_at, d.id) AS prev_end
    FROM scale_data d
    WHERE d.status = 'success'
)
SELECT s.id, s.serial_number, s.user_id, s.received_at, s.start_weight, s.current_weight, s.dispensed,
       w.name, w.location,
       (SELECT min(p.received_at) FROM scale_data p
         WHERE p.serial_number = s.serial_number AND p.status = 'progress'
           AND p.received_at > COALESCE(s.prev_end, '-infinity') AND p.received_at <= s.received_at) AS started_at
FROM s JOIN webcard w USING (serial_number)
{where}
ORDER BY s.received_at DESC, s.id DESC
LIMIT %s
"""


def list_sessions(serial: str | None = None, user_id: str | None = None,
                  time_from: str | None = None, time_to: str | None = None, limit: int = 50) -> list[dict]:
    """Finished sessions, newest first, optionally filtered (time_from/time_to in this PC's local time)."""
    where, args = [], []
    if serial:
        if not serial.isdigit():
            return []
        where.append("s.serial_number = %s")
        args.append(int(serial))
    if user_id:
        where.append("s.user_id = %s")
        args.append(user_id)
    t_from, t_to = _parse_local(time_from), _parse_local(time_to, end_of=True)
    if t_from:
        where.append("s.received_at >= %s")
        args.append(t_from)
    if t_to:
        where.append("s.received_at <= %s")
        args.append(t_to)
    sql = _SESSIONS_SQL.format(where=("WHERE " + " AND ".join(where)) if where else "")
    with connect() as c:
        rows = c.execute(sql, [*args, limit]).fetchall()
    out = []
    for r in rows:
        dur = (r["received_at"] - r["started_at"]).total_seconds() if r["started_at"] else None
        out.append({
            "id": r["id"],
            "serial_number": str(r["serial_number"]),
            "name": r["name"],
            "location": r["location"],
            "user_id": r["user_id"],
            "start_weight": r["start_weight"],
            "final_weight": r["current_weight"],
            "dispensed": r["dispensed"],
            "duration_s": round(dur) if dur is not None else None,
            "received_at": _local_text(r["received_at"]),
            "_t": r["received_at"],        # for sorting/matching in main.py, removed before sending
        })
    return out


def recent_successes(since: datetime) -> list[dict]:
    """'success' rows received since a time: used to tell which sessions the web saw live are saved already."""
    with connect() as c:
        rows = c.execute(
            "SELECT serial_number, received_at, current_weight FROM scale_data "
            "WHERE status = 'success' AND received_at >= %s", (since,)).fetchall()
    return [{"serial_number": str(r["serial_number"]), "received_at": r["received_at"],
             "current_weight": r["current_weight"]} for r in rows]


def count_sessions_today() -> int:
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    with connect() as c:
        return c.execute("SELECT count(*) AS n FROM scale_data WHERE status = 'success' AND received_at >= %s",
                         (midnight,)).fetchone()["n"]
