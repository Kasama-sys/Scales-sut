"""
Fake scales that publish to MQTT exactly like the ESP32 does.
Use it to test the web app and Node-RED when the real scale is not around.

    python simulator.py                    # 1 fake scale, serial_number 90000001
    python simulator.py --devices 2        # 90000001, 90000002
    python simulator.py --input 300 --rate 20

Each fake scale loops through the same steps as the real one:
    asleep (8 s) -> RUNNING: sends "progress" every second until Input is dispensed
    -> sends "success" once -> asleep again ...

Topic elex/<serial_number>, payload e.g.
    {"serial_number":90000001,"status":"progress","start_weight":1050.0,"current_weight":926.6,"user_id":"6501234"}
"""

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

try:
    import paho.mqtt.client as mqtt
    from dotenv import load_dotenv
except ImportError:
    sys.exit("Missing libraries -> run: pip install -r requirements.txt")

load_dotenv(Path(__file__).resolve().parent / ".env")


class FakeScale:
    def __init__(self, serial: int, args, client):
        self.serial = serial
        self.args = args
        self.client = client
        self.topic = f"{args.prefix}{serial}"
        self.last = None
        self.user_id = "-"
        self.sleep(first=True)

    def sleep(self, first=False):
        self.state = "ASLEEP"
        self.wake_at = time.time() + (random.uniform(1, 4) if first else self.args.sleep)

    def start(self):
        self.state = "RUNNING"
        self.input = round(self.args.input * random.uniform(0.9, 1.1), 1)
        self.user_id = random.choice(self.args.users)            # who typed in User ID on the scale
        self.start_weight = round(self.input + random.uniform(30, 80), 1)   # bag label weight
        self.current = self.start_weight
        self.done_at = None

    def step(self, dt: float):
        if self.state == "ASLEEP":
            if time.time() >= self.wake_at:          # someone pressed the button and START
                self.start()
            return
        # RUNNING: fluid flows out until Input is reached, then a 3 s hold like the scale
        if self.done_at is None:
            self.current = max(self.start_weight - self.input - random.uniform(0, 1),
                               self.current - self.args.rate * random.uniform(0.8, 1.2) * dt)
            if self.start_weight - self.current >= self.input:
                self.done_at = time.time()
        reading = round(self.current + random.gauss(0, self.args.noise), 1)
        if self.done_at is not None and time.time() - self.done_at >= 3:
            self.publish("success", reading)
            self.sleep()
        else:
            self.publish("progress", reading)

    def publish(self, status: str, current: float):
        msg = {"serial_number": self.serial, "status": status, "start_weight": self.start_weight, "current_weight": current,
               "user_id": self.user_id}
        self.client.publish(self.topic, json.dumps(msg), qos=1)
        self.last = (status, current)

    def describe(self) -> str:
        if self.state == "ASLEEP":
            return f"{self.serial}: asleep" + (f" (last {self.last[0]})" if self.last else "")
        return f"{self.serial}: {self.last[0] if self.last else '-':<8} user={self.user_id:<10} start={self.start_weight:7.1f} current={self.current:7.1f}"


def main():
    ap = argparse.ArgumentParser(description="Simulate scales over MQTT (same JSON as the ESP32)")
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--username", default=os.getenv("MQTT_USERNAME") or None)
    ap.add_argument("--password", default=os.getenv("MQTT_PASSWORD") or None)
    ap.add_argument("--prefix", default="elex/", help="topic prefix (default elex/)")
    ap.add_argument("--devices", type=int, default=1, help="number of fake scales (default 1)")
    ap.add_argument("--first-serial", "--first-tag", dest="first_serial", type=int, default=90000001,
                    help="serial_number of the first fake scale (default 90000001)")
    ap.add_argument("--input", type=float, default=200, help="typical Input in g (default 200)")
    ap.add_argument("--rate", type=float, default=10, help="flow speed in g/s (default 10)")
    ap.add_argument("--sleep", type=float, default=8, help="seconds asleep between sessions (default 8)")
    ap.add_argument("--users", nargs="+", default=["6501234", "6501235", "0012345"],
                    help="user_id values picked at random for each session (default 6501234 6501235 0012345)")
    ap.add_argument("--noise", type=float, default=0.3, help="reading noise in g (default 0.3)")
    args = ap.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim-{random.randint(0, 99999)}")
    if args.username:
        client.username_pw_set(args.username, args.password)
    try:
        client.connect(args.host, args.port, keepalive=30)
    except OSError as e:
        sys.exit(f"Cannot connect to MQTT broker {args.host}:{args.port} -> {e}")
    client.loop_start()

    scales = [FakeScale(args.first_serial + i, args, client) for i in range(args.devices)]
    print(f"Publishing {len(scales)} fake scale(s) to {args.host}:{args.port} "
          f"topics {', '.join(s.topic for s in scales)}  (Ctrl+C to stop)")
    last = time.time()
    try:
        while True:
            time.sleep(1)
            now = time.time()
            for s in scales:
                s.step(now - last)
            last = now
            print("  " + "   ".join(s.describe() for s in scales), flush=True)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
