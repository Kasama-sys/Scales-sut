"""SQLite (app.db): what only the web app needs — admin accounts and the secret link (token) in each QR code.

Scales (webcard) and their data (scale_data) are in PostgreSQL: see pgdb.py.
The old tables devices / sessions / results are kept in app.db but no longer used; on the first start
with PostgreSQL the names, locations and QR tokens in "devices" are copied over (copy_old_devices).
"""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'admin'
);
-- secret part of each scale's QR link /d/<token> (the scale itself is in PostgreSQL webcard)
CREATE TABLE IF NOT EXISTS qr_tokens (
    serial_number TEXT PRIMARY KEY,
    token         TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

PBKDF2_ITERATIONS = 200_000


@contextmanager
def get_conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# ---------- passwords ----------

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(dk.hex(), hash_hex)


# ---------- setup ----------

def init_db() -> None:
    with get_conn() as c:
        c.executescript(SCHEMA)
        exists = c.execute("SELECT 1 FROM users WHERE username = ?", (config.ADMIN_USERNAME,)).fetchone()
        if not exists:
            c.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                (config.ADMIN_USERNAME, hash_password(config.ADMIN_PASSWORD)),
            )


def get_meta(key: str) -> str | None:
    with get_conn() as c:
        row = c.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(key: str, value: str) -> None:
    with get_conn() as c:
        c.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                  (key, value))


def old_devices() -> list[dict]:
    """Scales registered before the move to PostgreSQL (old "devices" table), or [] if there is none."""
    with get_conn() as c:
        has = c.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'devices'").fetchone()
        if not has:
            return []
        cols = {r["name"] for r in c.execute("PRAGMA table_info(devices)")}
        loc = "location" if "location" in cols else "'' AS location"
        rows = c.execute(f"SELECT device_id, name, {loc}, token FROM devices").fetchall()
    return [dict(r) for r in rows]


# ---------- users ----------

def check_login(username: str, password: str) -> dict | None:
    with get_conn() as c:
        row = c.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row and verify_password(password, row["password_hash"]):
        return {"username": row["username"], "role": row["role"]}
    return None


# ---------- QR tokens ----------

def keep_token(serial: str, token: str) -> None:
    """Keep an existing token (from the old devices table) so printed QR codes keep working."""
    with get_conn() as c:
        c.execute("INSERT OR IGNORE INTO qr_tokens (serial_number, token) VALUES (?, ?)", (serial, token))


def token_for(serial: str) -> str:
    """The scale's QR token, made the first time it is needed."""
    with get_conn() as c:
        row = c.execute("SELECT token FROM qr_tokens WHERE serial_number = ?", (serial,)).fetchone()
        if row:
            return row["token"]
        token = secrets.token_urlsafe(16)
        c.execute("INSERT INTO qr_tokens (serial_number, token) VALUES (?, ?)", (serial, token))
        return token


def serial_for_token(token: str) -> str | None:
    with get_conn() as c:
        row = c.execute("SELECT serial_number FROM qr_tokens WHERE token = ?", (token,)).fetchone()
    return row["serial_number"] if row else None


def delete_token(serial: str) -> None:
    """The old QR code stops working; a new one is made if the scale is added again."""
    with get_conn() as c:
        c.execute("DELETE FROM qr_tokens WHERE serial_number = ?", (serial,))
