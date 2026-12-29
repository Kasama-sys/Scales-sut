"""Subscribes to the scales over MQTT and feeds each message into the StateStore.

Every scale publishes to its own topic elex/<serial_number>; we subscribe to MQTT_TOPIC (default "elex/+").
serial_number (8-digit number) in the JSON must match the topic. See state.py for the format.
Old firmware that still sends "Tag_ID" instead of "serial_number" is accepted too.
A scale seen for the first time is added to PostgreSQL webcard (name = its serial number).
"""

import json
import logging
import re
import secrets
from typing import Callable

import paho.mqtt.client as mqtt

from . import config, pgdb
from .state import StateStore

log = logging.getLogger("dialysis.mqtt")

SERIAL_RE = re.compile(r"^[1-9][0-9]{7}$")   # serial_number: 8 digits


class MqttBridge:
    def __init__(self, store: StateStore, on_change: Callable[[str, bool], None],
                 on_new_card: Callable[[dict], None] | None = None,
                 on_session: Callable[[dict], None] | None = None):
        self.store = store
        self.on_change = on_change       # called from the MQTT thread: (serial_number, new_result)
        self.on_new_card = on_new_card   # called after a scale was added to webcard
        self.on_session = on_session     # called with each finished session (first "success")
        self.known: set[str] = set()     # serial numbers already in webcard
        self.connected = False
        self.client: mqtt.Client | None = None

    def start(self) -> None:
        c = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"scale-web-{secrets.token_hex(3)}",
        )
        if config.MQTT_USERNAME:
            c.username_pw_set(config.MQTT_USERNAME, config.MQTT_PASSWORD)
        if config.MQTT_TLS:
            c.tls_set()
        c.on_connect = self._on_connect
        c.on_disconnect = self._on_disconnect
        c.on_message = self._on_message
        c.reconnect_delay_set(min_delay=1, max_delay=10)
        c.connect_async(config.MQTT_HOST, config.MQTT_PORT, keepalive=30)
        c.loop_start()
        self.client = c
        log.info("Connecting to MQTT broker %s:%s", config.MQTT_HOST, config.MQTT_PORT)

    def stop(self) -> None:
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()

    # ----- callbacks (MQTT thread) -----

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("MQTT connect failed: %s (check MQTT_USERNAME / MQTT_PASSWORD in .env)", reason_code)
            return
        self.connected = True
        client.subscribe(config.MQTT_TOPIC, qos=0)
        log.info("MQTT connected, subscribed to %s", config.MQTT_TOPIC)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False
        log.warning("MQTT disconnected: %s", reason_code)

    def _on_message(self, client, userdata, msg):
        text = msg.payload.decode(errors="ignore").strip()
        try:
            data = json.loads(text)
        except ValueError:
            log.warning("Not JSON on %s: %r", msg.topic, text[:80])
            return
        if not isinstance(data, dict):
            return
        sn = data.get("serial_number", data.get("Tag_ID"))
        serial = str(sn) if isinstance(sn, int) and not isinstance(sn, bool) else ""
        if not SERIAL_RE.match(serial):
            log.warning("Message without a valid serial_number on %s: %r", msg.topic, text[:80])
            return
        if msg.topic.rsplit("/", 1)[-1] != serial:
            log.warning("serial_number %s does not match topic %s", serial, msg.topic)
            return

        if serial not in self.known:
            try:
                card = pgdb.ensure_card(serial)
                self.known.add(serial)
                if self.on_new_card:
                    self.on_new_card(card)
            except Exception as e:          # PostgreSQL down: show it live anyway, try again next message
                log.warning("Could not add %s to webcard: %s", serial, e)

        result = self.store.update(serial, data)
        if result:
            log.info("Session finished on %s: %s", serial, result)
            if self.on_session:
                self.on_session(result)
        self.on_change(serial, result is not None)
