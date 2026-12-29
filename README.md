# IoT-LoadCall — เครื่องชั่งน้ำหนักสำหรับผู้ป่วยฟอกไต

## เฟส 1: Calibrate Load Cell

ทดสอบ load cell ช่วง 0–2000 g ทีละ 200 g ทำซ้ำ step ละ 10 รอบ (ยกออกแล้ววางใหม่ทุกรอบ)
บันทึกลง CSV แล้วคำนวณสมการแปลงค่า raw เป็นกรัม

### โครงสร้างโฟลเดอร์

```
firmware/loadcell_calib/loadcell_calib.ino   โค้ด ESP32 อ่านค่า raw จาก HX711
tools/calib_gui.py                           หน้าต่างดูค่า realtime + บันทึก CSV + วิเคราะห์  ⭐ ตัวหลัก
tools/collect_backup.py                      [สำรอง] เก็บข้อมูลแบบพิมพ์ใน Terminal
tools/analyze.py                             คำนวณสมการ ความแม่นยำ และวาดกราฟ
data/                                        ไฟล์ CSV ที่เก็บได้
results/                                     รายงาน, กราฟ และ calibration.json
webapp/                                      Web App (ดู webapp/คู่มือการเปิดเว็บ.md)
```

### อุปกรณ์

- ESP32 (ESP32 Dev Module)
- HX711
- Load cell 10 kg แบบแท่ง
- ขวดน้ำ และตาชั่งอ้างอิง (สูงสุด 3 kg)

### การต่อสาย

| Load cell | HX711 |
|---|---|
| แดง | E+ |
| ดำ | E− |
| ขาว | A− |
| เขียว | A+ |

| HX711 | ESP32 |
|---|---|
| VCC | 3V3 |
| GND | GND |
| DT | GPIO 26 (ย้ายจาก 27 เพราะชนกับ touch ของจอ) |
| SCK | GPIO 14 |

> ถ้าค่า raw **ลดลง**เมื่อวางน้ำหนัก ไม่ต้องแก้สาย สมการรองรับค่า SCALE ติดลบได้
> หรือจะสลับสาย A+/A− ก็ได้

**การยึด load cell:** ยึดปลายด้านหนึ่งกับฐาน และติดแผ่นวางของที่ปลายอีกด้าน
ให้ลูกศรบนตัว load cell ชี้ลง และเว้นช่องให้ส่วนกลางแท่งงอได้ ไม่ให้ชนฐาน

### 1. อัปโหลด firmware

1. Arduino IDE → Boards Manager → ติดตั้ง **esp32** (Espressif)
2. Library Manager → ติดตั้ง **HX711** (Bogdan Necula)
3. เลือกบอร์ด **ESP32 Dev Module**
4. เปิด `firmware/loadcell_calib/loadcell_calib.ino` แล้วกด Upload
5. **ทดสอบ:** เปิด Serial Monitor (115200, Newline) แล้วพิมพ์
   - `PING` → ต้องตอบ `PONG`
   - `LIVE ON` → แสดงค่าต่อเนื่อง ลองกด load cell แล้วดูว่าค่าเปลี่ยน จากนั้นพิมพ์ `LIVE OFF`
6. **ปิด Serial Monitor ก่อนเปิดโปรแกรม Python** เพราะใช้พอร์ตพร้อมกันไม่ได้

### 2. ติดตั้งไลบรารี Python

```bash
pip install -r requirements.txt
```

### 3. เก็บข้อมูลด้วยหน้าต่าง GUI

```bash
python tools/calib_gui.py
```

1. เลือก COM port แล้วกด **Connect** จะเห็นค่า raw ในช่องใหญ่ พร้อมไฟ **Stable** (เขียว) หรือ **Settling** (ส้ม)
2. **Step 0 g:** ไม่วางอะไรบน load cell
3. **Step ต่อไป:** เทน้ำลงขวด ชั่งบนตาชั่งอ้างอิง แล้วพิมพ์น้ำหนักจริงรวมขวดในช่อง **Actual weight**
4. เลือกโหมดบันทึก
   - **Manual:** วางขวด แล้วกด **● Record** ทีละรอบ ยกขวดออกแล้ววางใหม่ระหว่างรอบ
   - **Auto:** เลือกจำนวนรอบและระยะห่าง (วินาที) แล้วกด **▶ Start auto** โปรแกรมจะบันทึกเอง กด **■ Stop** เพื่อหยุดได้
5. ทุกครั้งที่บันทึก โปรแกรมจะรอให้ค่านิ่งก่อน แล้วเฉลี่ย 20 ค่า บันทึกลง `data/calib_<วันเวลา>.csv` ทันที
6. ครบจำนวนรอบต่อ step แล้ว โปรแกรมจะเลื่อนไป step ถัดไปให้เอง
7. กดผิดจังหวะ ให้กด **Undo last** เพื่อลบแถวล่าสุด
8. กด **Analyze** เพื่อดูผลและกราฟ หลังจากนั้นช่องใหญ่จะแสดงค่า**กรัม**ด้วย
   - ใช้ทดสอบความแม่นได้เลย เช่น วางขวดแล้วเทียบกับตาชั่งในครัว
   - กด **Tare** เพื่อตั้งค่ากรัมให้เป็น 0 (มีผลแค่การแสดงผล ไม่กระทบ CSV)

**ตัวสำรอง:** ถ้าหน้าต่าง GUI มีปัญหา ใช้ `python tools/collect_backup.py --port COM4` แบบพิมพ์ใน Terminal ได้

### 4. วิเคราะห์ผล (ถ้าไม่ได้กด Analyze ในหน้าต่าง)

```bash
python tools/analyze.py data/calib_XXXXXXXX_XXXXXX.csv
```

ได้ไฟล์ใน `results/` ดังนี้
- `_report.txt` มีค่า SCALE/OFFSET, R², RMSE, error สูงสุด, non-linearity, repeatability และตาราง error ของแต่ละ step
- `_plot.png` มีกราฟ raw vs น้ำหนัก และกราฟ error ของแต่ละรอบ
- `calibration.json` เก็บค่า SCALE/OFFSET ล่าสุด หน้าต่าง GUI ใช้ไฟล์นี้แปลง raw เป็นกรัม

### ข้อจำกัด

ความแม่นยำของการ calibrate จะดีได้ไม่เกินความแม่นของตาชั่งอ้างอิง
ถ้าจะใช้งานจริงใน รพ. ควร calibrate ใหม่ด้วยตุ้มน้ำหนักหรือตาชั่งที่ผ่านการรับรอง
และควรขยายช่วงทดสอบให้ครอบคลุม 0–5 kg
