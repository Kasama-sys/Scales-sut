# Node-RED: เก็บข้อมูลเครื่องชั่งลง Redis แล้วบันทึกลง PostgreSQL ทุก 5 นาที

```
ESP32 (elex/<serial_number>) ──MQTT──> broker ──> Node-RED ──> Redis (พักข้อมูล)
                                              │            │ ครบ 5 นาทีของเครื่องนั้น
                                              │            v
                                              └──────> PostgreSQL (เก็บถาวร) แล้วลบออกจาก Redis
```

## Flow ทำอะไร

1. **รับข้อมูล** จาก topic `elex/+` (ทุกเครื่องชั่ง) แล้วตรวจว่า `serial_number` เป็นเลข 8 หลัก (เฟิร์มแวร์เก่าที่ส่ง `Tag_ID` ก็รับได้) ตรงกับ topic และ `status` เป็น `progress` หรือ `success`
2. **เก็บลง Redis** ทุกข้อความ (`scale:<serial_number>:buf`)
   ข้อความ**แรก**ของเครื่องนั้นเริ่มนับถอยหลัง 5 นาที (`scale:<serial_number>:deadline`) ข้อความต่อๆ ไปไม่รีเซ็ตเวลา
3. **ทุก 5 วินาที** ไล่ดูทุกเครื่อง
   - เครื่องที่**ครบ 5 นาที** → เพิ่มเครื่องลงตาราง `webcard` ถ้ายังไม่มี → บันทึกทุกข้อความของรอบนั้นลงตาราง `scale_data` → ลบออกจาก Redis
   - เครื่องที่**ยังไม่ครบ** → รอต่อ (แต่ละเครื่องนับเวลาของตัวเอง)
   - ข้อความที่เข้ามาหลังจากครบแล้ว จะเริ่มนับ 5 นาทีรอบใหม่

ตัวอย่าง: node1 ส่งมาก่อน อีก 1:30 นาที node2 ส่งมา
ตอนนี้ node1 เหลือ 3:30 node2 เหลือ 5:00 → 3:30 ต่อมา node1 ถูกบันทึกก่อน node2 ยังเหลือ 1:30
ดูเวลาที่เหลือของทุกเครื่อง ได้ที่ตัวหนังสือใต้ node **"ครบ 5 นาที -> PostgreSQL"** เช่น `waiting: 48213907 3:12 | 55512345 0:45`

ถ้าบันทึกลง PostgreSQL ไม่สำเร็จ (เช่น database ปิดอยู่) ข้อมูลจะยังอยู่ใน Redis และลองใหม่ทุก 5 วินาที ไม่หาย ไม่ซ้ำ

## ติดตั้ง

### 1. Redis + PostgreSQL

**แบบ Docker Desktop (ง่ายที่สุด)**: ในโฟลเดอร์นี้

```bash
docker compose up -d
```

ได้ Redis ที่ `127.0.0.1:6379` และ PostgreSQL ที่ `127.0.0.1:5432` (user/pass/db = `scale`)

**แบบอื่น** (ติดตั้งเอง / เซิร์ฟเวอร์ของอาจารย์): ไม่ต้องแก้ flow แค่เปลี่ยนค่าในขั้นที่ 3

### 2. นำ flow เข้า Node-RED

1. เปิด Node-RED (`node-red` ใน cmd แล้วเข้า http://localhost:1880)
2. เมนูขวาบน ☰ → **Import** → **select a file to import** → เลือก `scale_storage_flow.json` → **Import**
   จะได้แท็บใหม่ชื่อ **Scale → Redis → PostgreSQL** (flow เดิมของคุณไม่ถูกแตะ)
3. ดับเบิลคลิก node **elex/+** → แก้ไอคอนดินสอข้าง Server **Elex broker** → แท็บ **Security**
   เช็กว่า Username = `elex`, Password = รหัส broker (ถ้าว่างให้พิมพ์ใส่)
4. กด **Deploy**
   ครั้งแรก Node-RED จะดาวน์โหลดไลบรารี `ioredis` และ `pg` ให้เอง (ต้องมีอินเทอร์เน็ต รอสักครู่)

### 3. ตั้งที่อยู่ Redis / PostgreSQL

ดับเบิลคลิกที่**ชื่อแท็บ** → ส่วน **Environment Variables**

| ชื่อ | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `REDIS_URL` | `redis://127.0.0.1:6379` | ที่อยู่ Redis (มีรหัส: `redis://:รหัส@host:6379`) |
| `PG_HOST`, `PG_PORT` | `127.0.0.1`, `5433` | ที่อยู่ PostgreSQL (เครื่องนี้ใช้ 5433 เพราะ 5432 มี PostgreSQL ตัวอื่น) |
| `PG_USER`, `PG_PASSWORD`, `PG_DATABASE` | `scale` | บัญชีและชื่อ database |
| `WINDOW_MS` | `300000` | เวลานับถอยหลัง (ms) 300000 = 5 นาที **ตอนทดสอบตั้ง 30000 (30 วินาที) จะได้ไม่ต้องรอนาน** |

แก้แล้วกด **Done** → **Deploy**

## เช็กว่าทำงาน

| ดูที่ | ควรเห็น |
|---|---|
| ใต้ node "เก็บใน Redis + เริ่มนับ 5 นาที" | `48213907: 12 cached, saves in 288s` |
| ใต้ node "ครบ 5 นาที -> PostgreSQL" | `waiting: 48213907 4:48` หรือ `PostgreSQL ready` |
| แท็บ Debug (ไอคอนแมลงขวามือ) | `cached` ทุกข้อความ, `saved to PostgreSQL` เมื่อครบเวลา |
| PostgreSQL | `docker exec -it scale-postgres psql -U scale -c "SELECT * FROM scale_data ORDER BY id DESC LIMIT 10;"` |
| Redis | `docker exec -it scale-redis redis-cli keys "scale:*"` |

ไม่มีเครื่องชั่งจริงก็ทดสอบได้ด้วย `python simulator.py` ในโฟลเดอร์ `webapp`

## ไฟล์

| ไฟล์ | คือ |
|---|---|
| `scale_storage_flow.json` | flow สำหรับ Import |
| `docker-compose.yml` | Redis + PostgreSQL บน Docker |
| `schema.sql` | โครงตาราง `webcard` + `scale_data` + ตัวอย่าง SQL (Node-RED และเว็บแอปสร้างตารางให้เองอยู่แล้ว) |
| `migrate_scale_readings.sql` | ย้ายข้อมูลเก่าจาก `scale_readings` มาตารางใหม่ (รันครั้งเดียวใน pgAdmin) |

## สัญลักษณ์สีใต้ node

| สี | ความหมาย |
|---|---|
| เขียว | เชื่อมต่อได้ / ทำงานปกติ |
| น้ำเงิน | มีเครื่องกำลังนับถอยหลัง |
| แดง | ต่อ Redis หรือ PostgreSQL ไม่ได้ (อ่านข้อความต่อท้าย) |

## ตารางใน PostgreSQL (ตั้งแต่ 18 ธ.ค. 2026)

| ตาราง | 1 แถว = | คอลัมน์ |
|---|---|---|
| `webcard` | เครื่องชั่ง 1 เครื่อง (การ์ดบนเว็บ) | `serial_number` (PK), `name`, `location` |
| `scale_data` | ข้อความ MQTT 1 ข้อความ | `id` (นับเพิ่มเอง), `serial_number` (อ้าง `webcard`), `user_id`, `received_at`, `saved_at`, `status`, `start_weight`, `current_weight`, `dispensed` |

เปลี่ยนจาก flow เก่า: ลบแท็บ flow เดิมก่อน แล้ว Import ไฟล์นี้ใหม่ → ตั้ง `PG_PORT` เป็น `5433` → Deploy
จากนั้นรัน `migrate_scale_readings.sql` ใน pgAdmin ครั้งเดียวเพื่อย้ายข้อมูลเก่า (ตาราง `scale_readings` เดิมไม่ถูกลบ)

