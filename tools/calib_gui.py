"""
Load Cell Calibration — หน้าต่างดูค่าแบบ realtime และบันทึกลง CSV

วิธีใช้:
    python tools/calib_gui.py

ต้องอัปโหลด firmware/loadcell_calib ลง ESP32 ก่อน และปิด Serial Monitor ของ Arduino IDE
(ใช้ COM port พร้อมกันไม่ได้)

โหมดบันทึก
    Manual : กด Record ทีละครั้ง (ยกขวดออกแล้ววางใหม่ระหว่างรอบได้)
    Auto   : กด Start แล้วโปรแกรมบันทึกเองตามจำนวนรอบที่เลือก เว้นระยะตามที่ตั้ง

ทุกครั้งที่บันทึก โปรแกรมจะรอให้ค่านิ่งก่อน แล้วเฉลี่ย 20 ค่า
CSV ใช้รูปแบบเดียวกับ collect_backup.py จึงใช้กับ analyze.py ได้เลย
"""

import csv
import datetime as dt
import json
import math
import os
import queue
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("ยังไม่ได้ติดตั้ง pyserial -> รัน: pip install -r requirements.txt")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
CAL_FILE = RESULTS_DIR / "calibration.json"
ANALYZE = ROOT / "tools" / "analyze.py"

BAUD = 115200
CSV_HEADER = [
    "timestamp", "target_g", "actual_g", "round",
    "raw_mean", "raw_std", "raw_min", "raw_max", "n_samples", "stable",
]

MAX_G = 2000
STEP_G = 200
SAMPLES_PER_RECORD = 20     # ค่าที่เฉลี่ยต่อ 1 รอบ (HX711 ~10 Hz -> ~2 วินาที)
STABLE_WINDOW = 10          # เทียบค่าเฉลี่ย 10 ค่าล่าสุด กับ 10 ค่าก่อนหน้า
STABLE_COUNTS = 300         # เกณฑ์ขั้นต่ำว่าค่านิ่ง (raw counts)
STABLE_TIMEOUT_S = 15       # รอค่านิ่งนานสุดเท่านี้ แล้วบันทึกพร้อมติดธงว่าไม่นิ่ง
NO_DATA_WARN_S = 3


class SerialReader(threading.Thread):
    """อ่านบรรทัดจาก ESP32 ในอีก thread แล้วส่งเข้า queue ให้หน้าต่าง"""

    def __init__(self, port: str, out: queue.Queue):
        super().__init__(daemon=True)
        self.out = out
        self.ser = serial.Serial(port, BAUD, timeout=0.3)
        self.running = True

    def send(self, cmd: str) -> None:
        try:
            self.ser.write((cmd + "\n").encode())
        except (serial.SerialException, OSError):
            pass

    def run(self) -> None:
        while self.running:
            try:
                line = self.ser.readline().decode(errors="ignore").strip()
            except (serial.SerialException, OSError) as e:
                if self.running:
                    self.out.put(("error", f"Serial error: {e}"))
                break
            if not line:
                continue
            if line.startswith("LIVE,"):
                try:
                    self.out.put(("raw", int(line[5:])))
                except ValueError:
                    pass
            elif line == "READY":
                self.out.put(("ready", None))
            elif line.startswith("ERR"):
                self.out.put(("error", f"ESP32: {line}"))

    def close(self) -> None:
        self.running = False
        self.send("LIVE OFF")
        time.sleep(0.1)
        try:
            self.ser.close()
        except Exception:
            pass


class CalibApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Load Cell Calibration")
        root.minsize(760, 640)

        self.q: queue.Queue = queue.Queue()
        self.reader: SerialReader | None = None
        self.buf: deque = deque(maxlen=400)       # (time, raw)
        self.last_data_t = 0.0
        self.connect_t = 0.0

        self.rows: list[dict] = []
        self.csv_path: Path | None = None
        self.rec: dict | None = None              # recording in progress
        self.auto_left = 0
        self.auto_after_id = None

        self.cal = self.load_cal()
        self.tare_raw: float | None = None

        self.build_ui()
        self.refresh_ports()
        self.update_round_label()
        self.root.after(50, self.poll)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        pad = {"padx": 8, "pady": 4}
        style = ttk.Style()
        style.configure("Big.TButton", font=("Segoe UI", 11, "bold"), padding=8)

        # --- connection ---
        f = ttk.Frame(self.root)
        f.pack(fill="x", **pad)
        ttk.Label(f, text="Port:").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(f, textvariable=self.port_var, width=28, state="readonly")
        self.port_cb.pack(side="left", padx=4)
        ttk.Button(f, text="↻", width=3, command=self.refresh_ports).pack(side="left")
        self.conn_btn = ttk.Button(f, text="Connect", command=self.toggle_connect)
        self.conn_btn.pack(side="left", padx=6)
        self.conn_lbl = tk.Label(f, text="● Disconnected", fg="#888")
        self.conn_lbl.pack(side="right")

        # --- big display ---
        disp = tk.Frame(self.root, bg="#1c2430")
        disp.pack(fill="x", padx=8, pady=6)
        tk.Label(disp, text="RAW", bg="#1c2430", fg="#9aa5b5", font=("Segoe UI", 10)).pack(pady=(8, 0))
        self.raw_lbl = tk.Label(disp, text="--", bg="#1c2430", fg="white", font=("Consolas", 48, "bold"))
        self.raw_lbl.pack()
        self.gram_lbl = tk.Label(disp, text="", bg="#1c2430", fg="#7fd1ff", font=("Consolas", 22, "bold"))
        self.gram_lbl.pack()
        self.stable_lbl = tk.Label(disp, text="", bg="#1c2430", fg="#9aa5b5", font=("Segoe UI", 11, "bold"))
        self.stable_lbl.pack(pady=(2, 8))

        f = ttk.Frame(self.root)
        f.pack(fill="x", padx=8)
        self.cal_lbl = ttk.Label(f, text="", foreground="#666")
        self.cal_lbl.pack(side="left")
        ttk.Button(f, text="Tare (zero grams)", command=self.tare).pack(side="right")
        self.update_cal_label()

        # --- step / weight ---
        box = ttk.LabelFrame(self.root, text="Step")
        box.pack(fill="x", **pad)
        ttk.Label(box, text="Target step (g):").grid(row=0, column=0, sticky="w", **pad)
        self.step_var = tk.StringVar(value="0")
        steps = [str(x) for x in range(0, MAX_G + 1, STEP_G)]
        self.step_cb = ttk.Combobox(box, textvariable=self.step_var, values=steps, width=8)
        self.step_cb.grid(row=0, column=1, sticky="w", **pad)
        self.step_cb.bind("<<ComboboxSelected>>", lambda e: self.on_step_change())
        self.step_cb.bind("<FocusOut>", lambda e: self.on_step_change())

        ttk.Label(box, text="Actual weight from reference scale (g):").grid(row=0, column=2, sticky="w", **pad)
        self.actual_var = tk.StringVar(value="0")
        self.actual_entry = ttk.Entry(box, textvariable=self.actual_var, width=10)
        self.actual_entry.grid(row=0, column=3, sticky="w", **pad)

        ttk.Label(box, text="Rounds per step:").grid(row=1, column=0, sticky="w", **pad)
        self.rps_var = tk.IntVar(value=10)
        ttk.Spinbox(box, from_=1, to=100, textvariable=self.rps_var, width=6,
                    command=self.update_round_label).grid(row=1, column=1, sticky="w", **pad)
        self.round_lbl = ttk.Label(box, text="", font=("Segoe UI", 11, "bold"))
        self.round_lbl.grid(row=1, column=2, columnspan=2, sticky="w", **pad)

        # --- mode ---
        box = ttk.LabelFrame(self.root, text="Record mode")
        box.pack(fill="x", **pad)
        self.mode_var = tk.StringVar(value="manual")
        ttk.Radiobutton(box, text="Manual — press Record each round", value="manual",
                        variable=self.mode_var, command=self.on_mode).grid(row=0, column=0, sticky="w", **pad)
        ttk.Radiobutton(box, text="Auto — record", value="auto",
                        variable=self.mode_var, command=self.on_mode).grid(row=1, column=0, sticky="w", **pad)
        self.auto_n_var = tk.IntVar(value=10)
        self.auto_n_sb = ttk.Spinbox(box, from_=1, to=500, textvariable=self.auto_n_var, width=6)
        self.auto_n_sb.grid(row=1, column=1, sticky="w")
        ttk.Label(box, text="rounds, every").grid(row=1, column=2, sticky="w", padx=4)
        self.auto_gap_var = tk.DoubleVar(value=3.0)
        self.auto_gap_sb = ttk.Spinbox(box, from_=0, to=600, increment=1, textvariable=self.auto_gap_var, width=6)
        self.auto_gap_sb.grid(row=1, column=3, sticky="w")
        ttk.Label(box, text="seconds").grid(row=1, column=4, sticky="w", padx=4)

        # --- buttons ---
        f = ttk.Frame(self.root)
        f.pack(fill="x", **pad)
        self.rec_btn = ttk.Button(f, text="● Record", style="Big.TButton", command=self.on_record_btn)
        self.rec_btn.pack(side="left")
        self.undo_btn = ttk.Button(f, text="Undo last", command=self.undo)
        self.undo_btn.pack(side="left", padx=6)
        ttk.Button(f, text="New file", command=self.new_file).pack(side="left")
        self.an_btn = ttk.Button(f, text="Analyze", command=self.analyze)
        self.an_btn.pack(side="right")

        # --- table ---
        cols = ("target_g", "actual_g", "round", "raw_mean", "raw_std", "stable")
        heads = ("Step (g)", "Actual (g)", "Round", "Raw mean", "Raw std", "Stable")
        tf = ttk.Frame(self.root)
        tf.pack(fill="both", expand=True, **pad)
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", height=8)
        for c, h in zip(cols, heads):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=100, anchor="e")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # --- status ---
        self.status_var = tk.StringVar(value="Select the ESP32 port and press Connect.")
        ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w").pack(fill="x", side="bottom")
        self.file_var = tk.StringVar(value="File: (created on first Record)")
        ttk.Label(self.root, textvariable=self.file_var, foreground="#666").pack(fill="x", side="bottom", padx=8)

        self.on_step_change()
        self.on_mode()

    # ------------------------------------------------------- connection
    def refresh_ports(self):
        ports = list(list_ports.comports())
        items = [f"{p.device} — {p.description}" for p in ports]
        self.port_cb["values"] = items
        if items and not self.port_var.get():
            self.port_var.set(items[0])

    def toggle_connect(self):
        if self.reader:
            self.disconnect()
            return
        sel = self.port_var.get()
        if not sel:
            messagebox.showwarning("Port", "No COM port found. Plug in the ESP32 and press ↻.")
            return
        port = sel.split(" — ")[0]
        try:
            self.reader = SerialReader(port, self.q)
        except serial.SerialException as e:
            messagebox.showerror("Cannot open port",
                                 f"{e}\n\nIf Arduino IDE Serial Monitor is open, close it and try again.")
            self.reader = None
            return
        self.reader.start()
        self.buf.clear()
        self.connect_t = time.time()
        self.last_data_t = 0.0
        self.conn_btn.config(text="Disconnect")
        self.set_conn("● Connecting...", "#c98a00")
        self.status("Connected to port. Waiting for ESP32 (it may restart)...")
        # ESP32 resets when the port opens -> send LIVE ON after it boots, and again later just in case
        self.root.after(1500, lambda: self.reader and self.reader.send("LIVE ON"))
        self.root.after(3500, lambda: self.reader and not self.buf and self.reader.send("LIVE ON"))

    def disconnect(self):
        self.stop_auto()
        self.rec = None
        if self.reader:
            self.reader.close()
            self.reader = None
        self.conn_btn.config(text="Connect")
        self.set_conn("● Disconnected", "#888")
        self.raw_lbl.config(text="--")
        self.gram_lbl.config(text="")
        self.stable_lbl.config(text="")
        self.update_buttons()

    def set_conn(self, text, color):
        self.conn_lbl.config(text=text, fg=color)

    # ------------------------------------------------------- main loop
    def poll(self):
        got = False
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "raw":
                    now = time.time()
                    self.buf.append((now, val))
                    self.last_data_t = now
                    got = True
                    if self.rec and self.rec["phase"] == "collect":
                        self.rec["samples"].append(val)
                elif kind == "ready":
                    if self.reader:
                        self.reader.send("LIVE ON")
                elif kind == "error":
                    self.status(val)
                    if val.startswith("Serial error"):
                        self.disconnect()
                        messagebox.showerror("Connection lost", val)
        except queue.Empty:
            pass

        if self.reader:
            if got:
                self.set_conn("● Connected", "#1f9d55")
                self.update_display()
            elif time.time() - max(self.last_data_t, self.connect_t) > NO_DATA_WARN_S:
                self.set_conn("● No data", "#d0342c")
                if self.last_data_t == 0:
                    self.status("No data from ESP32. Check firmware is uploaded and Serial Monitor is closed.")
            self.step_recording()

        self.update_buttons()
        self.root.after(50, self.poll)

    # ------------------------------------------------------- display
    def recent(self, n):
        return [v for _, v in list(self.buf)[-n:]]

    def is_stable(self):
        vals = self.recent(2 * STABLE_WINDOW)
        if len(vals) < 2 * STABLE_WINDOW:
            return None, None
        a, b = vals[:STABLE_WINDOW], vals[STABLE_WINDOW:]
        diff = abs(statistics.fmean(a) - statistics.fmean(b))
        noise = 3 * math.sqrt((statistics.pvariance(a) + statistics.pvariance(b)) / STABLE_WINDOW)
        return diff <= max(STABLE_COUNTS, noise), statistics.pstdev(vals)

    def update_display(self):
        vals = self.recent(5)
        if not vals:
            return
        raw = statistics.fmean(vals)
        self.raw_lbl.config(text=f"{raw:,.0f}")
        if self.cal:
            zero = self.tare_raw if self.tare_raw is not None else self.cal["offset"]
            g = (raw - zero) / self.cal["scale"]
            self.gram_lbl.config(text=f"{g:,.1f} g")
        else:
            self.gram_lbl.config(text="(not calibrated yet)")
        stable, sd = self.is_stable()
        if stable is None:
            self.stable_lbl.config(text="collecting...", fg="#9aa5b5")
        elif stable:
            self.stable_lbl.config(text=f"● Stable   (±{sd:,.0f} counts)", fg="#3ddc84")
        else:
            self.stable_lbl.config(text=f"● Settling   (±{sd:,.0f} counts)", fg="#ffb020")

    # ------------------------------------------------------- calibration file
    def load_cal(self):
        try:
            cal = json.loads(CAL_FILE.read_text(encoding="utf-8"))
            if cal.get("scale"):
                return cal
        except (OSError, ValueError):
            pass
        return None

    def update_cal_label(self):
        if self.cal:
            t = f"Calibration: scale {self.cal['scale']:.3f} counts/g  (from {', '.join(self.cal.get('source', []))})"
            if self.tare_raw is not None:
                t += "  · tared"
        else:
            t = "Calibration: none yet — grams appear after you press Analyze"
        self.cal_lbl.config(text=t)

    def tare(self):
        if not self.cal:
            messagebox.showinfo("Tare", "Run Analyze first to get a calibration.")
            return
        vals = self.recent(10)
        if not vals:
            return
        self.tare_raw = statistics.fmean(vals)
        self.update_cal_label()
        self.status("Tared: grams display now reads 0 at the current load (display only, CSV is not affected).")

    # ------------------------------------------------------- step / round
    def target(self):
        try:
            return int(float(self.step_var.get()))
        except ValueError:
            return None

    def on_step_change(self):
        t = self.target()
        if t == 0:
            self.actual_var.set("0")
            self.actual_entry.config(state="disabled")
        else:
            self.actual_entry.config(state="normal")
            if self.actual_var.get() == "0":
                self.actual_var.set("")
        self.update_round_label()

    def next_round(self):
        t = self.target()
        return sum(1 for r in self.rows if r["target_g"] == t) + 1

    def update_round_label(self):
        try:
            rps = int(self.rps_var.get())
        except (tk.TclError, ValueError):
            rps = 10
        n = self.next_round()
        if n > rps:
            self.round_lbl.config(text=f"Step done ({rps}/{rps}) ✓", foreground="#1f9d55")
        else:
            self.round_lbl.config(text=f"Next round: {n} / {rps}", foreground="")

    def advance_step_if_done(self):
        try:
            rps = int(self.rps_var.get())
        except (tk.TclError, ValueError):
            return False
        t = self.target()
        if t is None or self.next_round() <= rps:
            return False
        nxt = t + STEP_G
        if nxt > MAX_G:
            self.status("All steps done! Press Analyze.")
            messagebox.showinfo("Done", "All steps are recorded. Press Analyze to see the result.")
            return True
        self.step_var.set(str(nxt))
        self.actual_var.set("")
        self.on_step_change()
        self.status(f"Step {t} g done. Next: pour water to about {nxt} g, weigh it, type the actual weight.")
        messagebox.showinfo("Next step", f"Step {t} g done.\n\nPour water to about {nxt} g,\n"
                                         f"weigh it on the reference scale,\nthen type the actual weight.")
        self.actual_entry.focus_set()
        return True

    # ------------------------------------------------------- recording
    def on_mode(self):
        auto = self.mode_var.get() == "auto"
        state = "normal" if auto else "disabled"
        self.auto_n_sb.config(state=state)
        self.auto_gap_sb.config(state=state)
        self.update_buttons()

    def update_buttons(self):
        busy = self.rec is not None or self.auto_left > 0
        if self.mode_var.get() == "auto":
            self.rec_btn.config(text="■ Stop" if busy else "▶ Start auto")
        else:
            self.rec_btn.config(text="Recording..." if busy else "● Record")
        can = self.reader is not None and bool(self.buf)
        self.rec_btn.config(state="normal" if can and (self.mode_var.get() == "auto" or not busy) else "disabled")
        self.undo_btn.config(state="normal" if self.rows and not busy else "disabled")

    def validate(self):
        t = self.target()
        if t is None or t < 0:
            messagebox.showwarning("Step", "Target step must be a number in grams.")
            return None
        if t == 0:
            return t, 0.0
        try:
            actual = float(self.actual_var.get())
            if actual <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Actual weight", "Type the actual weight from the reference scale (g).")
            self.actual_entry.focus_set()
            return None
        return t, actual

    def on_record_btn(self):
        if self.mode_var.get() == "auto":
            if self.rec or self.auto_left:
                self.stop_auto()
                self.rec = None
                self.status("Auto stopped.")
                return
            if not self.validate():
                return
            try:
                self.auto_left = int(self.auto_n_var.get())
            except (tk.TclError, ValueError):
                return
            self.start_record()
        else:
            self.start_record()

    def start_record(self):
        self.auto_after_id = None
        v = self.validate()
        if not v:
            self.stop_auto()
            return
        t, actual = v
        self.rec = {"phase": "stable", "t0": time.time(), "samples": [],
                    "target": t, "actual": actual, "stable": True}
        self.status("Waiting for the reading to settle... (hands off the scale)")

    def step_recording(self):
        r = self.rec
        if not r:
            return
        if r["phase"] == "stable":
            stable, _ = self.is_stable()
            waited = time.time() - r["t0"]
            if stable or waited > STABLE_TIMEOUT_S:
                r["stable"] = bool(stable)
                r["phase"] = "collect"
                r["samples"] = []
                self.status(f"Reading {SAMPLES_PER_RECORD} samples...")
        elif r["phase"] == "collect" and len(r["samples"]) >= SAMPLES_PER_RECORD:
            self.finish_record()

    def finish_record(self):
        r = self.rec
        self.rec = None
        s = r["samples"][:SAMPLES_PER_RECORD]
        row = {
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
            "target_g": r["target"],
            "actual_g": r["actual"],
            "round": self.next_round_for(r["target"]),
            "raw_mean": round(statistics.fmean(s), 2),
            "raw_std": round(statistics.stdev(s), 2) if len(s) > 1 else 0.0,
            "raw_min": min(s),
            "raw_max": max(s),
            "n_samples": len(s),
            "stable": int(r["stable"]),
        }
        self.rows.append(row)
        self.write_csv()
        self.tree.insert("", "end", values=(
            row["target_g"], f"{row['actual_g']:.1f}", row["round"],
            f"{row['raw_mean']:,.1f}", f"{row['raw_std']:.1f}", "✓" if row["stable"] else "✗ not stable"))
        self.tree.yview_moveto(1)
        warn = "" if row["stable"] else "  ⚠ reading was not stable — consider Undo"
        self.status(f"Saved step {row['target_g']} g round {row['round']}: raw {row['raw_mean']:,.1f}{warn}")
        self.root.bell()
        self.update_round_label()

        if self.auto_left > 0:
            self.auto_left -= 1
            if self.advance_step_if_done():
                self.stop_auto()
            elif self.auto_left > 0:
                try:
                    gap = max(0.0, float(self.auto_gap_var.get()))
                except (tk.TclError, ValueError):
                    gap = 3.0
                self.status(self.status_var.get() + f"   · next in {gap:.0f}s ({self.auto_left} left)")
                self.auto_after_id = self.root.after(int(gap * 1000), self.start_record)
            else:
                self.status(self.status_var.get() + "   · auto finished")
        else:
            self.advance_step_if_done()

    def next_round_for(self, target):
        return sum(1 for r in self.rows if r["target_g"] == target) + 1

    def stop_auto(self):
        self.auto_left = 0
        if self.auto_after_id:
            self.root.after_cancel(self.auto_after_id)
            self.auto_after_id = None

    # ------------------------------------------------------- file
    def write_csv(self):
        if self.csv_path is None:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            self.csv_path = DATA_DIR / f"calib_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
            self.file_var.set(f"File: {self.csv_path}")
        with self.csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_HEADER)
            w.writeheader()
            w.writerows(self.rows)

    def undo(self):
        if not self.rows:
            return
        row = self.rows.pop()
        items = self.tree.get_children()
        if items:
            self.tree.delete(items[-1])
        self.write_csv()
        self.step_var.set(str(row["target_g"]))
        if row["target_g"]:
            self.actual_var.set(str(row["actual_g"]))
        self.on_step_change()
        self.status(f"Removed step {row['target_g']} g round {row['round']}.")

    def new_file(self):
        if self.rows and not messagebox.askyesno("New file", "Start a new CSV file? The current file is kept on disk."):
            return
        self.stop_auto()
        self.rec = None
        self.rows.clear()
        self.csv_path = None
        self.tree.delete(*self.tree.get_children())
        self.file_var.set("File: (created on first Record)")
        self.step_var.set("0")
        self.on_step_change()
        self.status("New file. Start from step 0 g.")

    # ------------------------------------------------------- analyze
    def analyze(self):
        if not self.csv_path or len({r["actual_g"] for r in self.rows}) < 2:
            messagebox.showinfo("Analyze", "Record at least 2 different weights first (e.g. 0 g and 200 g).")
            return
        self.an_btn.config(state="disabled")
        self.status("Analyzing...")
        csv_path = self.csv_path

        def work():
            env = dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
            p = subprocess.run([sys.executable, str(ANALYZE), str(csv_path), "--out-dir", str(RESULTS_DIR)],
                               capture_output=True, text=True, encoding="utf-8", env=env)
            self.root.after(0, lambda: self.show_analysis(p, csv_path))

        threading.Thread(target=work, daemon=True).start()

    def show_analysis(self, p, csv_path):
        self.an_btn.config(state="normal")
        if p.returncode != 0:
            messagebox.showerror("Analyze failed", (p.stderr or p.stdout)[-1500:])
            self.status("Analyze failed.")
            return
        self.cal = self.load_cal()
        self.tare_raw = None
        self.update_cal_label()
        self.status("Analysis done. Grams are now shown under the raw value.")

        win = tk.Toplevel(self.root)
        win.title("Calibration result")
        txt = tk.Text(win, font=("Consolas", 10), width=90, height=34)
        txt.insert("1.0", p.stdout)
        txt.config(state="disabled")
        txt.pack(fill="both", expand=True)
        plot = RESULTS_DIR / f"{csv_path.stem}_plot.png"
        bar = ttk.Frame(win)
        bar.pack(fill="x", pady=4)
        if plot.exists():
            ttk.Button(bar, text="Open graph", command=lambda: os.startfile(plot)).pack(side="left", padx=6)
        ttk.Button(bar, text="Open results folder", command=lambda: os.startfile(RESULTS_DIR)).pack(side="left")
        ttk.Button(bar, text="Close", command=win.destroy).pack(side="right", padx=6)

    # ------------------------------------------------------- misc
    def status(self, text):
        self.status_var.set(text)

    def on_close(self):
        if self.rec or self.auto_left:
            if not messagebox.askyesno("Quit", "Recording is in progress. Quit anyway?"):
                return
        self.disconnect()
        self.root.destroy()


def main():
    root = tk.Tk()
    CalibApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
