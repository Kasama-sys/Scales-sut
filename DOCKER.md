# รันบน Docker Desktop

`docker-compose.yml` (โฟลเดอร์นี้) เปิด 3 อย่างพร้อมกัน:

| service | container | พอร์ตบนเครื่อง | แทนที่ |
|---|---|---|---|
| Redis 7 | `scale-redis` | **6380** | `redis-server` ใน conda |
| PostgreSQL 17 | `scale-postgres` | **5434** | `pg_ctl ... -p 5433` ใน conda |
| เว็บแอป (FastAPI) | `scale-web` | **8000** | `python run.py` |

Node-RED ยังรันบนเครื่องเหมือนเดิม (`node-red`) แค่เปลี่ยนที่อยู่ Redis/PostgreSQL ของแท็บ
พอร์ตตั้งไว้ไม่ให้ชนกับของ conda (6379, 5432, 5433) เปลี่ยนได้ใน `.env` ข้างไฟล์ compose

## ครั้งแรก

1. ติดตั้งและเปิด **Docker Desktop**
2. เปิดไฟล์ `.env` (ข้าง `docker-compose.yml`) แก้ `PUBLIC_BASE_URL` เป็น IP ของเครื่องในวง Wi-Fi
   (ดูด้วย `ipconfig` → IPv4 Address) เช่น `http://192.168.31.140:8000` — ใช้ทำ QR code
3. **(ถ้าต้องการย้ายข้อมูลเก่าจาก PostgreSQL ของ conda)** ทำข้อ "ย้ายข้อมูลเก่า" ด้านล่างก่อน
4. เปิดทุกอย่าง (Command Prompt ในโฟลเดอร์ `IoT-LoadCall`)
   ```
   cd "D:\year3 (2)\iot\project\IoT-LoadCall"
   docker compose up -d --build
   ```
5. **คัดลอกบัญชี admin และ QR เดิมเข้า container (ครั้งเดียว)** — ไม่ทำก็ได้ แต่ QR ที่พิมพ์ไว้จะใช้ไม่ได้
   และต้อง login ด้วยบัญชีจาก `webapp/.env`
   ```
   docker cp webapp\app.db scale-web:/data/app.db
   docker compose restart web
   ```
   แล้วเปิดเว็บ http://localhost:8000
6. **Node-RED**: ดับเบิลคลิกแท็บ "Scale → Redis → PostgreSQL" แก้ตัวแปร
   `REDIS_URL` = `redis://127.0.0.1:6380` และ `PG_PORT` = `5434` → Done → **Deploy**
7. **pgAdmin**: Register → Server ใหม่ Host `127.0.0.1` Port `5434` user/password `scale` / `scale`

ไม่ต้องเปิด `redis-server`, `pg_ctl` และ `python run.py` ของ conda อีก (เปิดพร้อมกันได้ เพราะพอร์ตไม่ชน แต่จะงงว่าข้อมูลไปลงที่ไหน)

## ย้ายข้อมูลเก่า (ทำครั้งเดียว ก่อนข้อ 4)

```
conda activate redisNprogress
pg_ctl -D "%USERPROFILE%\scale-pgdata" -l "%USERPROFILE%\scale-pg.log" -o "-p 5433" start
pg_dump -p 5433 -U scale --no-owner --no-acl scale > scale_backup.sql

docker compose up -d postgres
docker exec -i scale-postgres psql -U scale -d scale < scale_backup.sql

pg_ctl -D "%USERPROFILE%\scale-pgdata" stop
```
ได้ตาราง `webcard`, `scale_data` (และ `scale_readings` เก่า) ครบใน Docker
ถ้ามีบรรทัด error เกี่ยวกับ `SET ...` ข้ามได้ (pg_dump ของ conda ใหม่กว่า PostgreSQL ใน Docker)
ไฟล์ `scale_backup.sql` เก็บไว้เป็นสำรองได้

## ใช้งานประจำวัน

| ทำอะไร | คำสั่ง |
|---|---|
| เปิด | `docker compose up -d` (หรือกด ▶ ใน Docker Desktop) |
| ปิด | `docker compose down` — ข้อมูลไม่หาย |
| ดู log เว็บ | `docker compose logs -f web` |
| แก้โค้ดเว็บ / build หน้าเว็บใหม่ / แก้ `requirements.txt` | `docker compose up -d --build web` (สร้าง image ใหม่) |
| แก้ `webapp/.env` | `docker compose up -d web` |
| เข้า psql | `docker exec -it scale-postgres psql -U scale -d scale` |
| เช็ก Redis | `docker exec -it scale-redis redis-cli ping` |
| ลบ container ทั้งหมดแล้วสร้างใหม่จาก image | `docker compose down` แล้ว `docker compose up -d` (ข้อมูลอยู่ใน volume ไม่หาย) |
| สำรอง SQLite ของเว็บออกมา | `docker cp scale-web:/data/app.db app_backup.db` |
| ลบข้อมูลทั้งหมด (PostgreSQL + admin/QR) | `docker compose down -v` (ระวัง!) |

ตั้ง `restart: unless-stopped` ไว้ ถ้าเปิด Docker Desktop ตอนเปิดเครื่อง ทั้ง 3 ตัวจะเปิดเอง

## หมายเหตุ

- เว็บรันจาก **image** (`webapp/Dockerfile`): โค้ดและหน้าเว็บ `webapp/frontend/dist` ถูกคัดลอกเข้า image ตอน `--build`
  ไม่ได้อ่านจากโฟลเดอร์ `webapp` ตรงๆ แก้อะไรแล้วต้อง `docker compose up -d --build web`
- ข้อมูลที่ต้องเก็บอยู่ใน volume: `pgdata` (PostgreSQL), `redisdata` (Redis), `webdata` (SQLite: admin + QR)
  ลบ container หรือสร้าง image ใหม่ข้อมูลไม่หาย
- `webapp/.env` ไม่ถูกใส่ใน image แต่ compose ส่งค่าเข้าไปตอนรัน (`env_file`)
  ค่าที่ทับใน container: `PG_HOST=postgres`, `PG_PORT=5432`, `DB_PATH=/data/app.db`, `PUBLIC_BASE_URL` จาก `.env`
- simulator ยังรันบนเครื่องได้เหมือนเดิม (`python simulator.py ...` ใน env `webiot`) เพราะส่งผ่าน MQTT broker
- `node-red/docker-compose.yml` เป็นไฟล์เก่า (Redis + PostgreSQL อย่างเดียว) ใช้ไฟล์นี้แทน

## เปิดเว็บให้เข้าจากอินเทอร์เน็ต (ใช้คอมเครื่องนี้เป็น server)

ใช้ **ngrok** ต่อจากเครื่องออกไปข้างนอก ไม่ต้องตั้งค่า router หรือเปิดพอร์ต ได้ลิงก์ HTTPS
บัญชีฟรีได้ dev domain 1 อัน (เช่น `xxx.ngrok-free.dev`) ที่ **ไม่เปลี่ยน** แม้ปิดเปิดใหม่ QR จึงพิมพ์ครั้งเดียวใช้ได้ตลอด

### ก่อนเปิด (สำคัญ — ทุกคนในอินเทอร์เน็ตจะเห็นหน้า login)

1. เปลี่ยนรหัสผ่าน admin ให้ยาวและเดายาก (`ADMIN_PASSWORD` ใน `.env` ใช้แค่ตอนสร้างบัญชีครั้งแรก แก้ `.env` ไม่ได้เปลี่ยนรหัสเดิม)
   ```
   docker exec scale-web python set_password.py Beam "รหัสใหม่อย่างน้อย10ตัว"
   ```
2. `SECRET_KEY` ใน `webapp/.env` ต้องเป็นข้อความสุ่มยาวๆ ที่ไม่มีใครรู้ (ตั้งไว้แล้ว อย่าส่งไฟล์ `.env` ให้ใคร)
3. QR ของแต่ละเครื่องจะเปิดได้จากทุกที่ ใครได้รูป QR ก็เห็นค่าชั่งและ User ID ของเครื่องนั้น

### ตั้งค่าครั้งแรก

1. สมัคร https://ngrok.com (ฟรี) → หน้า **Your Authtoken** คัดลอก token
2. หน้า **Domains** ดู dev domain ของบัญชี (เช่น `abc-xyz.ngrok-free.dev`)
3. แก้ `.env` (ข้าง `docker-compose.yml`)
   ```
   NGROK_AUTHTOKEN=<token>
   PUBLIC_BASE_URL=https://abc-xyz.ngrok-free.dev
   ```
4. เปิดทุกอย่างพร้อม ngrok
   ```
   docker compose --profile online up -d
   ```
5. เปิด `https://abc-xyz.ngrok-free.dev` จากมือถือที่ใช้เน็ตมือถือ (ไม่ใช่ Wi-Fi เดียวกัน) เพื่อเช็กว่าเข้าได้จริง
   ดูสถานะ/คนที่เข้าได้ที่ http://localhost:4040
6. พิมพ์ QR ทุกเครื่องใหม่ (ลิงก์เปลี่ยนจาก IP ในวง Wi-Fi เป็นลิงก์ ngrok)

| ทำอะไร | คำสั่ง |
|---|---|
| เปิดแบบออนไลน์ | `docker compose --profile online up -d` |
| ปิดเฉพาะ ngrok (กลับเป็นใช้ในวง Wi-Fi) | `docker compose stop ngrok` |
| ปิดทั้งหมด | `docker compose --profile online down` |

**ข้อจำกัดของ ngrok ฟรี:** ใช้ได้ 1 ลิงก์, ปริมาณข้อมูลจำกัดต่อเดือน (ประมาณ 1 GB) และคนที่เปิดครั้งแรกจากเบราว์เซอร์อาจเจอหน้าเตือนของ ngrok ให้กด Visit Site ก่อน
**คอมต้องเปิดอยู่และ Docker Desktop ต้องรันอยู่** ปิดคอม = เว็บล่ม

**ทางเลือกไม่ต้องสมัคร (ทดสอบเร็วๆ):** Cloudflare Quick Tunnel ได้ลิงก์ `xxx.trycloudflare.com` แบบสุ่ม เปลี่ยนทุกครั้งที่เปิดใหม่ (QR ต้องพิมพ์ใหม่ทุกครั้ง)
```
docker run --rm -it --network iot-loadcall_default cloudflare/cloudflared tunnel --url http://web:8000
```
