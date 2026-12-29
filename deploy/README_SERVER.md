# ย้ายระบบขึ้นเซิร์ฟเวอร์จริง (119.59.99.155)

บนเซิร์ฟเวอร์จะรันใน Docker 3 ตัว: **Redis + เว็บแอป + Node-RED**
ส่วน **PostgreSQL ใช้ตัวกลางที่มีอยู่แล้วบนเซิร์ฟเวอร์** (พอร์ต 8084) โดยสร้างฐานข้อมูลใหม่ชื่อ `iot_scale`
ฐานข้อมูลของงานอื่นใน PostgreSQL ตัวนี้ไม่ถูกแตะ
พอย้ายเสร็จ ปิดคอมตัวเองได้เลย ไม่ต้องเปิด Docker Desktop, Node-RED หรือ conda ในเครื่องอีก

| บริการ | ใครเข้าได้ | ที่อยู่ |
|---|---|---|
| เว็บแอป | ทุกคนในอินเทอร์เน็ต | https://scales.electsut.com (ตรง ๆ: http://119.59.99.155:8095) |
| Node-RED editor | เฉพาะผ่าน SSH tunnel | http://localhost:1880 (ตอนเปิด tunnel) |
| PostgreSQL กลาง (pgAdmin) | ต่อตรงได้ | 119.59.99.155:8084, user postgres, ฐานข้อมูล iot_scale |
| Redis | ไม่เปิดออกนอกเซิร์ฟเวอร์ | - |
| MQTT broker | เหมือนเดิม | 119.59.99.155:8883 (ไม่ต้องแก้เฟิร์มแวร์) |

คำสั่งที่ขึ้นต้นด้วย `C:\>` รันบนคอม Windows (cmd), ที่ขึ้นต้นด้วย `#` รันบนเซิร์ฟเวอร์ (หลัง `ssh root@119.59.99.155`)

---

## ขั้นที่ 1: เช็กเซิร์ฟเวอร์

```
C:\> ssh root@119.59.99.155
# cat /etc/os-release          # ดูว่าเป็น Ubuntu/Debian รุ่นไหน
# docker --version             # มี Docker แล้วหรือยัง
# ss -tlnp | grep -E ':(8095|1880) '    # ว่างแปลว่าพอร์ตไม่ชนใคร
# df -h /                      # พื้นที่ว่างควรเหลือ > 5 GB
```

ถ้ายังไม่มี Docker (Ubuntu/Debian):
```
# curl -fsSL https://get.docker.com | sh
# systemctl enable --now docker
# docker compose version       # ต้องขึ้น v2.x
```

> ⚠️ ถ้า broker (mosquitto) บนเครื่องนี้รันอยู่ใน Docker อยู่แล้ว **ห้าม** ลบหรือ `docker system prune` ของเดิม ให้เพิ่มของเราเข้าไปเท่านั้น

## ขั้นที่ 2: ส่งไฟล์ขึ้นเซิร์ฟเวอร์

บนคอม เปิด cmd ในโฟลเดอร์ `IoT-LoadCall` (ไฟล์ `scale-server.tar.gz` เตรียมไว้แล้วใน `deploy\`)

```
C:\> cd /d "D:\year3 (2)\iot\project\IoT-LoadCall"
C:\> scp deploy\scale-server.tar.gz root@119.59.99.155:/opt/
```

บนเซิร์ฟเวอร์:
```
# mkdir -p /opt/scale && cd /opt/scale
# tar xzf /opt/scale-server.tar.gz
# ls                           # ต้องเห็น deploy  node-red  webapp
```

## ขั้นที่ 3: ตั้งค่า (สร้างฐานข้อมูล + .env สองไฟล์)

**3.0 สร้างฐานข้อมูล `iot_scale` ใน PostgreSQL กลาง** (ครั้งเดียว)
```
# docker run --rm -it postgres:17-alpine psql -h 119.59.99.155 -p 8084 -U postgres -c "CREATE DATABASE iot_scale;"
```
ใส่รหัสผ่าน postgres เมื่อถาม (พิมพ์แล้วจะไม่ขึ้นตัวอักษร เป็นเรื่องปกติ) ต้องขึ้น `CREATE DATABASE`
ถ้าขึ้น `already exists` แปลว่ามีอยู่แล้ว ใช้ต่อได้ ตาราง `webcard` กับ `scale_data` เว็บแอปจะสร้างให้เองตอนเปิดครั้งแรก

**3.1 การเชื่อมต่อฐานข้อมูล** — `deploy/.env`
```
# cd /opt/scale/deploy
# cp .env.example .env
# nano .env                    # แก้บรรทัด PG_PASSWORD=<รหัส postgres>  (Ctrl+O Enter Ctrl+X เพื่อบันทึก)
# grep PG_ .env                # ต้องเห็น HOST 119.59.99.155, PORT 8084, USER postgres, DATABASE iot_scale
```

**3.2 เว็บแอป** — `webapp/.env`
```
# cd /opt/scale/webapp
# cp .env.example .env
# openssl rand -hex 32         # ได้ข้อความสุ่ม ใช้เป็น SECRET_KEY
# nano .env
```
ค่าที่ต้องใส่:
```
MQTT_HOST=119.59.99.155
MQTT_PORT=8883
MQTT_USERNAME=elex
MQTT_PASSWORD=<รหัส MQTT เดิม>
MQTT_TOPIC=elex/+
MQTT_TLS=0
PUBLIC_BASE_URL=https://scales.electsut.com
SECRET_KEY=<ข้อความสุ่มจาก openssl>
ADMIN_USERNAME=Beam
ADMIN_PASSWORD=<รหัสใหม่ อย่างน้อย 10 ตัว ห้ามใช้รหัสเดิม>
```
บรรทัด PG_* ในไฟล์นี้ไม่ต้องแก้ (docker-compose ใส่ค่าที่ถูกให้เอง)

## ขั้นที่ 4: เปิดระบบ

```
# cd /opt/scale/deploy
# docker compose up -d --build
# docker compose ps            # 3 ตัว: scale-redis (healthy), scale-web, scale-nodered
# docker compose logs --tail 30 web
```
ใน log เว็บควรเห็นว่าต่อ MQTT ได้และ PostgreSQL พร้อม

**เรื่องพอร์ตเว็บ:** พอร์ต 8000 เข้าจากอินเทอร์เน็ตไม่ได้ (โดนบล็อก) จึงใช้ **8095** ซึ่งเปิดใน ufw ไว้แล้ว
ตั้งใน `deploy/.env` ว่า `WEB_PORT=8095` และ `PUBLIC_BASE_URL=https://scales.electsut.com` (โดเมนนี้ชี้มาที่เว็บและมี HTTPS แล้ว ลิงก์ใน QR ใช้ค่านี้)

ทดสอบ: เปิด https://scales.electsut.com จากมือถือที่ใช้เน็ตมือถือ แล้ว login ด้วย Beam + รหัสใหม่

## ขั้นที่ 5: ตั้ง Node-RED

**5.1 เปิด SSH tunnel** (ค้างหน้าต่างนี้ไว้ตลอดที่ใช้ Node-RED/pgAdmin)
```
C:\> ssh -L 1880:localhost:1880 root@119.59.99.155
```
> ถ้า Node-RED ในคอมยังเปิดอยู่ ให้ปิดก่อน ไม่งั้นพอร์ต 1880 ในคอมจะชนกัน

**5.2** เปิด http://localhost:1880 ในเบราว์เซอร์คอม → เมนู ☰ → **Import** → เลือกไฟล์
`deploy\nodered\scale_storage_flow.server.json` (ในคอม) → Import

**5.3** ดับเบิลคลิกแท็บ **Scale → Redis → PostgreSQL** → Environment variables:
- `PG_PASSWORD` = รหัส postgres (ค่าเดียวกับใน `deploy/.env`)
- ค่าอื่นตั้งไว้ให้แล้ว: REDIS_URL `redis://redis:6379`, PG_HOST `119.59.99.155`, PG_PORT `8084`, PG_USER `postgres`, PG_DATABASE `iot_scale`

**5.4** ดับเบิลคลิกโหนด MQTT in → แก้ไขตัว broker → แท็บ Security ใส่ username `elex` และรหัสผ่าน MQTT
(ไฟล์ flow ที่ export มาจะไม่มีรหัสผ่านติดมา)

**5.5** กด **Deploy** ครั้งแรก Node-RED จะดาวน์โหลดโมดูล `ioredis` และ `pg` ให้เอง (รอ 1–2 นาที)
ดูว่าทำงานได้: `# docker compose logs --tail 50 nodered` ต้องไม่มี error เรื่อง Redis/PostgreSQL

**ตั้งรหัสผ่านให้ Node-RED editor (แนะนำ):** ตอนนี้ editor เปิดเฉพาะ 127.0.0.1 ของเซิร์ฟเวอร์ เข้าได้ผ่าน SSH เท่านั้น ถ้าจะตั้งรหัสเพิ่ม ดู https://nodered.org/docs/user-guide/runtime/securing-node-red

## ขั้นที่ 6: ย้ายข้อมูลเก่าจากคอม (ถ้าต้องการ)

ข้ามได้ถ้าจะเริ่มฐานข้อมูลใหม่ (การ์ดเครื่องชั่งจะถูกเพิ่มเองเมื่อเครื่องส่งข้อมูลเข้ามา)

**6.1 บนคอม** (เปิด Docker Desktop ชั่วคราว):
```
C:\> cd /d "D:\year3 (2)\iot\project\IoT-LoadCall"
C:\> docker exec scale-postgres pg_dump -U scale -d scale -Fc -f /tmp/scale.dump
C:\> docker cp scale-postgres:/tmp/scale.dump scale.dump
C:\> docker cp scale-web:/data/app.db app.db
C:\> scp scale.dump app.db root@119.59.99.155:/opt/scale/
```
(`app.db` คือบัญชีผู้ใช้และลิงก์ QR เดิม ถ้าย้ายไป QR token เดิมยังใช้ได้ แต่ **รหัสผ่าน admin จะกลับเป็นรหัสเดิมในคอม** ต้องเปลี่ยนใหม่ใน 6.3)

**6.2 บนเซิร์ฟเวอร์:**
```
# cd /opt/scale/deploy
# docker compose stop web nodered
# docker run --rm -it -v /opt/scale:/work postgres:17-alpine pg_restore -h 119.59.99.155 -p 8084 -U postgres -d iot_scale --clean --if-exists --no-owner /work/scale.dump
# docker cp ../app.db scale-web:/data/app.db
# docker compose start web nodered
```
(ใส่รหัส postgres เมื่อถาม `--no-owner` ทำให้ตารางเป็นของ user postgres แทน user `scale` ในคอม)

**6.3 เปลี่ยนรหัสผ่าน admin** (ต้องทำถ้าย้าย app.db มา):
```
# docker exec scale-web python set_password.py Beam "รหัสใหม่อย่างน้อย10ตัว"
```

## ขั้นที่ 7: เก็บงาน

- พิมพ์ QR ใหม่ทุกเครื่อง (หน้า admin → ปุ่ม QR) ลิงก์จะเป็น `https://scales.electsut.com/d/...`
- **pgAdmin:** เพิ่ม server ใหม่ Host `119.59.99.155`, Port `8084`, Username `postgres`, Maintenance database `iot_scale` (ไม่ต้องเปิด tunnel) ใน PostgreSQL ตัวนี้มีฐานข้อมูลของงานอื่นด้วย ดู/แก้เฉพาะ `iot_scale`
- ในคอม: ปิด Node-RED ตัวเดิม และ `docker compose down` ของเดิม ไม่งั้นจะมี 2 ระบบเขียนข้อมูลซ้ำกัน
- เฟิร์มแวร์ไม่ต้องแก้ (ส่งไป broker เดิม)

---

## คำสั่งใช้ประจำ (บนเซิร์ฟเวอร์ ใน /opt/scale/deploy)

| ต้องการ | คำสั่ง |
|---|---|
| ดูสถานะ | `docker compose ps` |
| ดู log | `docker compose logs -f web` / `nodered` |
| รีสตาร์ต | `docker compose restart web` |
| อัปเดตเว็บหลังแก้โค้ด | ส่งโฟลเดอร์ `webapp` ขึ้นมาใหม่ แล้ว `docker compose up -d --build web` |
| ดูข้อมูลด่วน | `docker run --rm -it postgres:17-alpine psql -h 119.59.99.155 -p 8084 -U postgres -d iot_scale -c "SELECT * FROM webcard;"` |
| สำรองฐานข้อมูล | `docker run --rm -it -v /opt/scale:/work postgres:17-alpine pg_dump -h 119.59.99.155 -p 8084 -U postgres -d iot_scale -Fc -f /work/backup-$(date +%F).dump` |
| ปิดทั้งหมด | `docker compose down` (ข้อมูลไม่หาย) |

**ห้ามใช้ `docker compose down -v`** เพราะ `-v` ลบ volume = ลบบัญชีผู้ใช้/QR ของเว็บ และ flow ของ Node-RED
**ห้ามแตะ container อื่นบนเซิร์ฟเวอร์** รวมถึงตัว PostgreSQL ที่เปิดพอร์ต 8084 (ห้าม restart/stop) เพราะงานอื่นใช้อยู่ด้วย

ระบบตั้ง `restart: unless-stopped` ไว้ เซิร์ฟเวอร์รีบูตแล้วจะเปิดเองทุกตัว

## ความปลอดภัย

- เว็บเป็น http ธรรมดา (ไม่มี HTTPS) รหัสผ่านตอน login วิ่งแบบไม่เข้ารหัส ถ้าได้โดเมนมาทีหลัง เพิ่ม HTTPS ได้โดยไม่ต้องแก้ส่วนอื่น
- ห้ามส่ง `.env` ทั้งสองไฟล์ให้ใคร และห้ามขึ้น git
- หน้า QR เปิดได้โดยไม่ต้อง login ใครได้รูป QR จะเห็นค่าชั่งและ User ID ของเครื่องนั้น
- ควรใช้ SSH key แทนรหัสผ่าน root
