# Frontend — React + TypeScript

หน้าเว็บ Scale Monitor เวอร์ชัน React + TypeScript (Vite) ทำงานเหมือนหน้าเดิมใน `../static/` ทุกอย่าง
backend (FastAPI, MQTT, SQLite, API, WebSocket) **ไม่ได้เปลี่ยน** ใช้ `python run.py` ตัวเดิม

| หน้า | URL | ไฟล์ |
|---|---|---|
| Login | `/login` | `src/pages/LoginPage.tsx` |
| Admin dashboard | `/admin` | `src/pages/AdminPage.tsx` |
| Monitor (QR) | `/d/<token>` | `src/pages/MonitorPage.tsx` |

## ติดตั้ง (ครั้งแรกครั้งเดียว)

ต้องมี **Node.js 20.19+ หรือ 22+** (จาก nodejs.org)

```bash
cd /d "D:\year3 (2)\iot\project\IoT-LoadCall\webapp\frontend"
npm install
```

## ใช้งานจริง: build แล้วเปิดผ่าน run.py

```bash
npm run build          # ได้โฟลเดอร์ dist/
cd ..
python run.py          # เปิด http://localhost:8000 ตามเดิม
```

`run.py` จะเสิร์ฟหน้า React จาก `frontend/dist` ให้เอง ถ้ายังไม่ได้ build จะใช้หน้า HTML เดิมใน `static/` แทน
ถ้า build ใหม่ตอน `run.py` เปิดอยู่ ให้ปิดแล้วเปิด `run.py` ใหม่หนึ่งครั้ง (ครั้งแรกที่มี `dist/`)

## ตอนพัฒนา: แก้โค้ดแล้วเห็นผลทันที

เปิด 2 terminal

```bash
# terminal 1 (โฟลเดอร์ webapp)
python run.py

# terminal 2 (โฟลเดอร์ webapp/frontend)
npm run dev            # เปิด http://localhost:5173
```

Vite ส่งต่อ `/api` และ `/ws` ไปที่ `localhost:8000` ให้ (ตั้งไว้ใน `vite.config.ts`)
ลิงก์ QR ยังชี้ไปที่พอร์ต 8000 ตามเดิม

## โครงสร้าง

```
src/
  main.tsx                 จุดเริ่ม React
  App.tsx                  เลือกหน้าตาม URL
  types.ts                 รูปแบบข้อมูลจาก backend (DevicePayload, ResultRow, ...)
  styles.css               CSS เดิม (เปลี่ยนสีทั้งเว็บที่ :root)
  lib/api.ts               fetch + แปลง error ของ FastAPI + 401 -> /login
  lib/useLiveSocket.ts     WebSocket ต่อใหม่อัตโนมัติ (1 s ... 10 s)
  lib/format.ts            จัดรูปแบบตัวเลข g และป้ายสถานะ
  components/              Badge, การ์ดเครื่องชั่ง, ตารางผล, QR modal, กราฟ (Chart.js)
  pages/                   Login / Admin / Monitor
```

| คำสั่ง | ใช้ทำอะไร |
|---|---|
| `npm run dev` | dev server + hot reload |
| `npm run build` | เช็ก TypeScript แล้ว build ลง `dist/` |
| `npm run typecheck` | เช็ก TypeScript อย่างเดียว |
