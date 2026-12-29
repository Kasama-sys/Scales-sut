"""
หน้าต่างเครื่องชั่ง (ใช้คู่กับ firmware/scale/scale.ino)

วิธีใช้
    python tools/scale_gui.py
    1) เลือก COM port แล้วกด Connect
    2) ดูน้ำหนักตัวใหญ่กลางจอ
    3) ปุ่ม Tare = ตั้งศูนย์ที่น้ำหนักตอนนี้, ปุ่ม "ศูนย์จาก cal" = ยกเลิก Tare

บอร์ดส่งข้อความมาเป็นบรรทัด เช่น  W,1000.3,234290  (กรัม, raw)
"""

import queue
import threading
import time
from collections import deque

import tkinter as tk
from tkinter import messagebox, ttk

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    raise SystemExit("ต้องติดตั้ง pyserial ก่อน:  pip install pyserial")

BAUD = 115200
STABLE_COUNT = 4      # ดูค่าล่าสุด 4 ค่า (~2 วินาที)
STABLE_RANGE_G = 1.0  # ถ้าค่าแกว่งไม่เกินนี้ ถือว่านิ่ง
NO_DATA_S = 3.0       # ไม่ได้ค่าเกินนี้ = ขาดการเชื่อมต่อ


class SerialReader:
    """อ่านบรรทัดจากบอร์ดใน thread แยก แล้วใส่คิวให้หน้าต่างดึงไปแสดง"""

    def __init__(self, port):
        self.ser = serial.Serial(port, BAUD, timeout=0.3)
        self.q = queue.Queue()
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            try:
                line = self.ser.readline().decode("utf-8", errors="replace").strip()
            except (serial.SerialException, OSError):
                self.q.put("ERR,DISCONNECTED")
                break
            if line:
                self.q.put(line)

    def send(self, cmd):
        try:
            self.ser.write((cmd + "\n").encode())
        except (serial.SerialException, OSError):
            self.q.put("ERR,DISCONNECTED")

    def close(self):
        self.running = False
        try:
            self.ser.close()
        except Exception:
            pass


class ScaleApp:
    def __init__(self, root):
        self.root = root
        self.reader = None
        self.recent = deque(maxlen=STABLE_COUNT)
        self.last_data = 0.0

        root.title("เครื่องชั่ง")
        root.geometry("520x360")
        root.minsize(420, 300)

        # ---- แถวบน: เลือกพอร์ต ----
        top = ttk.Frame(root, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Port").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_box = ttk.Combobox(top, textvariable=self.port_var, width=12, state="readonly")
        self.port_box.pack(side="left", padx=6)
        ttk.Button(top, text="รีเฟรช", command=self.refresh_ports).pack(side="left")
        self.conn_btn = ttk.Button(top, text="Connect", command=self.toggle_connect)
        self.conn_btn.pack(side="left", padx=6)

        # ---- ตรงกลาง: น้ำหนักตัวใหญ่ ----
        self.weight_lbl = tk.Label(root, text="---", font=("Tahoma", 64, "bold"))
        self.weight_lbl.pack(expand=True)
        self.stable_lbl = tk.Label(root, text="ยังไม่ได้เชื่อมต่อ", font=("Tahoma", 16))
        self.stable_lbl.pack()
        self.raw_lbl = tk.Label(root, text="", font=("Tahoma", 10), fg="gray")
        self.raw_lbl.pack(pady=(2, 8))

        # ---- แถวล่าง: ปุ่ม ----
        bottom = ttk.Frame(root, padding=10)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Tare (ตั้งศูนย์)", command=lambda: self.send("T")).pack(side="left", expand=True, fill="x", padx=4)
        ttk.Button(bottom, text="ศูนย์จาก cal", command=lambda: self.send("Z")).pack(side="left", expand=True, fill="x", padx=4)

        self.status_var = tk.StringVar(value="เลือก COM port แล้วกด Connect")
        ttk.Label(root, textvariable=self.status_var, padding=(10, 0, 10, 8)).pack(fill="x")

        self.refresh_ports()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll()

    # ---------- พอร์ต ----------
    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports()]
        self.port_box["values"] = ports
        if ports and self.port_var.get() not in ports:
            self.port_var.set("COM4" if "COM4" in ports else ports[0])

    def toggle_connect(self):
        if self.reader:
            self.disconnect("ตัดการเชื่อมต่อแล้ว")
            return
        port = self.port_var.get()
        if not port:
            messagebox.showwarning("เครื่องชั่ง", "ยังไม่ได้เลือก COM port")
            return
        try:
            self.reader = SerialReader(port)
        except serial.SerialException as e:
            messagebox.showerror("เครื่องชั่ง", f"เปิด {port} ไม่ได้\n(ปิด Serial Monitor / calib_gui ก่อนหรือยัง?)\n\n{e}")
            return
        self.last_data = time.time()
        self.recent.clear()
        self.conn_btn.config(text="Disconnect")
        self.stable_lbl.config(text="กำลังรอค่า...", fg="black")
        self.status_var.set(f"เชื่อมต่อ {port} แล้ว")

    def disconnect(self, msg):
        if self.reader:
            self.reader.close()
            self.reader = None
        self.conn_btn.config(text="Connect")
        self.weight_lbl.config(text="---")
        self.stable_lbl.config(text="ยังไม่ได้เชื่อมต่อ", fg="black")
        self.raw_lbl.config(text="")
        self.status_var.set(msg)

    def send(self, cmd):
        if not self.reader:
            self.status_var.set("ยังไม่ได้เชื่อมต่อ")
            return
        self.reader.send(cmd)

    # ---------- อ่านข้อความจากบอร์ด ----------
    def handle_line(self, line):
        parts = line.split(",")
        if parts[0] == "W" and len(parts) >= 3:
            try:
                grams, raw = float(parts[1]), float(parts[2])
            except ValueError:
                return
            self.last_data = time.time()
            self.recent.append(grams)
            self.weight_lbl.config(text=f"{grams:,.1f} g")
            self.raw_lbl.config(text=f"raw {raw:,.0f}")
            if len(self.recent) == STABLE_COUNT and max(self.recent) - min(self.recent) <= STABLE_RANGE_G:
                self.stable_lbl.config(text="● นิ่งแล้ว", fg="green")
            else:
                self.stable_lbl.config(text="○ ยังไม่นิ่ง", fg="orange")
        elif line == "OK,TARE":
            self.recent.clear()
            self.status_var.set("ตั้งศูนย์แล้ว (Tare)")
        elif line == "OK,ZERO":
            self.recent.clear()
            self.status_var.set("ใช้ศูนย์จากค่า cal แล้ว")
        elif line == "ERR,NOT_READY":
            self.status_var.set("บอร์ดยังเก็บค่าไม่ครบ ลองกด Tare อีกครั้ง")
        elif line == "ERR,NO_DATA":
            self.stable_lbl.config(text="HX711 ไม่ตอบ — เช็กสาย DT/SCK", fg="red")
        elif line == "ERR,DISCONNECTED":
            self.disconnect("สาย USB หลุด / บอร์ดถูกถอด")
        elif line == "READY":
            self.status_var.set("บอร์ดเพิ่งรีสตาร์ท")
        elif line.startswith("DATA,") or line.startswith("LIVE,") or line == "PONG":
            self.status_var.set("บอร์ดยังเป็น firmware calib — อัป firmware/scale ก่อน")

    def poll(self):
        if self.reader:
            try:
                while True:
                    self.handle_line(self.reader.q.get_nowait())
                    if not self.reader:
                        break
            except queue.Empty:
                pass
            if self.reader and time.time() - self.last_data > NO_DATA_S:
                self.stable_lbl.config(text="ไม่ได้รับค่าจากบอร์ด", fg="red")
        self.root.after(100, self.poll)

    def on_close(self):
        if self.reader:
            self.reader.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    ScaleApp(root)
    root.mainloop()
