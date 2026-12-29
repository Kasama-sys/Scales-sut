"""App settings, read from webapp/.env (see .env.example)."""

import os
import socket
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _lan_ip() -> str:
    """IP of this PC on the local network (used in QR links so phones can open them)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is actually sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# MQTT
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME") or None
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD") or None
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "elex/+")             # every scale publishes to elex/<serial_number>
MQTT_TLS = os.getenv("MQTT_TLS", "0") == "1"                # 1 = encrypted connection (broker must support it)

# Web server
APP_PORT = int(os.getenv("APP_PORT", "8000"))
PUBLIC_BASE_URL = (os.getenv("PUBLIC_BASE_URL") or f"http://{_lan_ip()}:{APP_PORT}").rstrip("/")
SECRET_KEY = os.getenv("SECRET_KEY") or "dev-secret-change-me"

# Default admin account (created on first start)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# Storage
DB_PATH = BASE_DIR / os.getenv("DB_PATH", "app.db")            # SQLite: admin accounts + QR tokens

# PostgreSQL (same database as Node-RED): webcard + scale_data
PG_HOST = os.getenv("PG_HOST", "127.0.0.1")
PG_PORT = int(os.getenv("PG_PORT", "5433"))
PG_USER = os.getenv("PG_USER", "scale")
PG_PASSWORD = os.getenv("PG_PASSWORD", "scale")
PG_DATABASE = os.getenv("PG_DATABASE", "scale")

# Behaviour
OFFLINE_AFTER_S = float(os.getenv("OFFLINE_AFTER_S", "25"))   # no data for this long -> offline (scale sends every 1-10 s)
HISTORY_SECONDS = int(os.getenv("HISTORY_SECONDS", "300"))     # chart window kept in memory
