"""
[ตัวสำรอง] เก็บข้อมูล calibrate load cell แบบพิมพ์ใน Terminal
ตัวหลักคือหน้าต่าง GUI: python tools/calib_gui.py

เก็บข้อมูล calibrate load cell จาก ESP32 (firmware/loadcell_calib) ลงไฟล์ CSV

วิธีใช้:
    python tools/collect_backup.py                 # หา COM port อัตโนมัติ
    python tools/collect_backup.py --port COM5
    python tools/collect_backup.py --max 2000 --step 200 --rounds 10 --samples 20

ขั้นตอนต่อ step:
    1) เทน้ำลงขวด ชั่งบนตาชั่งอ้างอิง แล้วพิมพ์น้ำหนักจริง (g) — รวมน้ำหนักขวด
    2) วางขวดบน load cell -> กด Enter -> โปรแกรมรอค่านิ่ง แล้วอ่านค่าเฉลี่ย
    3) ยกขวดออกแล้ววางใหม่ ทำซ้ำจนครบจำนวนรอบ
"""

import argparse
import csv
import datetime as dt
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("ยังไม่ได้ติดตั้ง pyserial -> รัน: pip install -r requirements.txt")

CSV_HEADER = [
    "timestamp", "target_g", "actual_g", "round",
    "raw_mean", "raw_std", "raw_min", "raw_max", "n_samples", "stable",
]


@dataclass
class Reading:
    mean: float
    std: float
    vmin: int
    vmax: int
    n: int


class Scale:
    def __init__(self, port: str, baud: int):
        self.ser = serial.Serial(port, baud, timeout=0.5)
        time.sleep(2.0)  # บอร์ดอาจ reset ตอนเปิดพอร์ต
        self.ser.reset_input_buffer()
        self._send("LIVE OFF")
        time.sleep(0.2)
        self.ser.reset_input_buffer()
        for _ in range(5):
            if self._command("PING", "PONG", timeout=1.5) is not None:
                return
        raise RuntimeError(f"ไม่ได้รับ PONG จาก {port} — ตรวจว่าอัปโหลด firmware แล้ว และ baud ถูกต้อง")

    def _send(self, cmd: str):
        self.ser.write((cmd + "\n").encode())
        self.ser.flush()

    def _command(self, cmd: str, prefix: str, timeout: float):
        self._send(cmd)
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.ser.readline().decode(errors="ignore").strip()
            if not line:
                continue
            if line.startswith(prefix):
                return line
            if line.startswith("ERR"):
                raise RuntimeError(f"ESP32 ตอบกลับ: {line}")
        return None

    def read(self, n: int) -> Reading:
        # HX711 ~10 Hz -> เผื่อเวลา 0.15 s/ค่า
        line = self._command(f"R {n}", "DATA,", timeout=n * 0.15 + 3)
        if line is None:
            raise RuntimeError("หมดเวลารอข้อมูลจาก ESP32")
        _, mean, std, vmin, vmax, cnt = line.split(",")
        return Reading(float(mean), float(std), int(vmin), int(vmax), int(cnt))

    def close(self):
        self.ser.close()


def find_port() -> str:
    ports = list(list_ports.comports())
    if not ports:
        sys.exit("ไม่พบ COM port — เสียบสาย USB แล้วลองใหม่ หรือระบุ --port")
    if len(ports) == 1:
        return ports[0].device
    print("พบหลายพอร์ต:")
    for i, p in enumerate(ports):
        print(f"  [{i}] {p.device}  {p.description}")
    while True:
        s = input("เลือกหมายเลขพอร์ต: ").strip()
        if s.isdigit() and int(s) < len(ports):
            return ports[int(s)].device


def ask(prompt: str) -> str:
    s = input(prompt).strip().lower()
    if s == "q":
        raise KeyboardInterrupt
    return s


def ask_float(prompt: str) -> float:
    while True:
        s = ask(prompt)
        try:
            v = float(s)
            if v >= 0:
                return v
        except ValueError:
            pass
        print("  กรุณาพิมพ์ตัวเลข (กรัม) เช่น 203.5")


def wait_stable(scale: Scale, settle_s: float, stable_counts: float, tries: int) -> bool:
    """รอให้ค่านิ่ง: อ่าน 2 ชุด ชุดละ 10 ค่า ถ้าค่าเฉลี่ยต่างกันไม่เกินเกณฑ์ถือว่านิ่ง"""
    time.sleep(settle_s)
    for i in range(tries):
        a = scale.read(10)
        b = scale.read(10)
        diff = abs(a.mean - b.mean)
        noise = 3 * math.sqrt((a.std ** 2 + b.std ** 2) / 10)
        limit = max(stable_counts, noise)
        if diff <= limit:
            return True
        print(f"  ...ค่ายังไม่นิ่ง (ต่างกัน {diff:.0f} counts) รออีกครั้ง [{i + 1}/{tries}]")
    return False


def main():
    ap = argparse.ArgumentParser(description="เก็บข้อมูล calibrate load cell ลง CSV")
    ap.add_argument("--port", help="COM port เช่น COM5 (ไม่ใส่ = หาอัตโนมัติ)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--max", type=int, default=2000, help="น้ำหนักสูงสุด (g) ค่าเริ่มต้น 2000")
    ap.add_argument("--step", type=int, default=200, help="ระยะห่างแต่ละ step (g) ค่าเริ่มต้น 200")
    ap.add_argument("--rounds", type=int, default=10, help="จำนวนรอบต่อ step ค่าเริ่มต้น 10")
    ap.add_argument("--samples", type=int, default=20, help="จำนวนค่าที่เฉลี่ยต่อรอบ ค่าเริ่มต้น 20")
    ap.add_argument("--settle", type=float, default=2.0, help="เวลารอหลังวางของ (วินาที)")
    ap.add_argument("--stable-counts", type=float, default=300,
                    help="เกณฑ์ค่านิ่ง (raw counts) ค่าเริ่มต้น 300")
    ap.add_argument("--out", help="ไฟล์ CSV ปลายทาง (ไม่ใส่ = data/calib_<วันเวลา>.csv)")
    args = ap.parse_args()

    out = Path(args.out) if args.out else (
        Path(__file__).resolve().parent.parent / "data"
        / f"calib_{dt.datetime.now():%Y%m%d_%H%M}.csv"
    )
    out.parent.mkdir(parents=True, exist_ok=True)

    port = args.port or find_port()
    print(f"กำลังเชื่อมต่อ {port} ...")
    scale = Scale(port, args.baud)
    print("เชื่อมต่อสำเร็จ\n")

    steps = list(range(0, args.max + 1, args.step))
    print(f"แผนการทดสอบ: {steps} g, step ละ {args.rounds} รอบ, รอบละ {args.samples} ค่า")
    print(f"บันทึกที่: {out}")
    print("พิมพ์ q แล้ว Enter เมื่อไรก็ได้เพื่อหยุด (ข้อมูลที่เก็บแล้วยังอยู่ในไฟล์)\n")

    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)
        f.flush()
        try:
            for target in steps:
                print("=" * 60)
                print(f"STEP {target} g")
                if target == 0:
                    actual = 0.0
                    print("เอาทุกอย่างออกจาก load cell")
                else:
                    actual = ask_float(
                        f"เทน้ำให้ได้ประมาณ {target} g (รวมขวด) ชั่งบนตาชั่งอ้างอิง\n"
                        f"แล้วพิมพ์น้ำหนักจริงที่อ่านได้ (g): "
                    )

                r = 1
                while r <= args.rounds:
                    if target == 0:
                        ask(f"[รอบ {r}/{args.rounds}] ตรวจว่าไม่มีอะไรบน load cell แล้วกด Enter ")
                    elif r == 1:
                        ask(f"[รอบ {r}/{args.rounds}] วางขวดบน load cell แล้วกด Enter ")
                    else:
                        ask(f"[รอบ {r}/{args.rounds}] ยกขวดออก แล้ววางกลับใหม่ แล้วกด Enter ")

                    stable = wait_stable(scale, args.settle, args.stable_counts, tries=5)
                    rd = scale.read(args.samples)
                    flag = "" if stable else "  (!! ค่าไม่นิ่ง)"
                    print(f"  raw mean = {rd.mean:.1f}  std = {rd.std:.1f}  "
                          f"min/max = {rd.vmin}/{rd.vmax}{flag}")

                    ans = ask("  Enter = บันทึก, r = ทำรอบนี้ใหม่: ")
                    if ans == "r":
                        continue

                    writer.writerow([
                        dt.datetime.now().isoformat(timespec="seconds"),
                        target, actual, r,
                        f"{rd.mean:.2f}", f"{rd.std:.2f}", rd.vmin, rd.vmax, rd.n,
                        int(stable),
                    ])
                    f.flush()
                    r += 1

                if target != 0:
                    print("ยกขวดออกจาก load cell\n")
            print("\nเก็บข้อมูลครบแล้ว")
        except KeyboardInterrupt:
            print("\nหยุดการเก็บข้อมูล")
        finally:
            scale.close()

    print(f"ไฟล์: {out}")
    print(f"วิเคราะห์ต่อด้วย: python tools/analyze.py \"{out}\"")


if __name__ == "__main__":
    main()
