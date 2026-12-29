-- ฐานข้อมูลเครื่องชั่ง (PostgreSQL)  —  2 ตาราง
-- Node-RED และเว็บแอปสร้างตารางให้เองตอนเริ่ม (CREATE ... IF NOT EXISTS) ไฟล์นี้มีไว้ดู/สร้างเองใน pgAdmin
--
--   webcard     1 แถว = เครื่องชั่ง 1 เครื่อง (การ์ดบนเว็บ)
--   scale_data  1 แถว = ข้อความ MQTT 1 ข้อความ (progress ทุก 1 วินาที, success ตอนจบ)
--               serial_number อ้างอิง webcard  ->  JOIN ดูชื่อ/สถานที่ได้

CREATE TABLE IF NOT EXISTS webcard (
    serial_number  BIGINT PRIMARY KEY,                -- เลข 8 หลักของเครื่อง (เดิมชื่อ Tag_ID)
    name           TEXT   NOT NULL,                   -- ชื่อเครื่อง (เครื่องใหม่ = เลข serial ไปก่อน แก้บนเว็บได้)
    location       TEXT   NOT NULL DEFAULT ''         -- สถานที่
);

CREATE TABLE IF NOT EXISTS scale_data (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,   -- นับเพิ่มเอง (แบบ AUTO_INCREMENT ของ MySQL)
    serial_number   BIGINT      NOT NULL REFERENCES webcard (serial_number),
    user_id         TEXT,                             -- ผู้ใช้ที่กรอกบนเครื่องก่อน START (ตัวเลข 1-10 หลัก)
    received_at     TIMESTAMPTZ NOT NULL,             -- เวลาที่ Node-RED ได้รับข้อความ
    saved_at        TIMESTAMPTZ NOT NULL DEFAULT now(),  -- เวลาที่บันทึกลง PostgreSQL (ครบรอบ 5 นาที)
    status          TEXT        NOT NULL CHECK (status IN ('progress', 'success')),
    start_weight    REAL,                             -- g น้ำหนักถุงตอนกด START
    current_weight  REAL,                             -- g ค่าจาก load cell
    dispensed       REAL                              -- g = start_weight - current_weight
);
CREATE INDEX IF NOT EXISTS scale_data_serial_time ON scale_data (serial_number, received_at);
CREATE INDEX IF NOT EXISTS scale_data_success_time ON scale_data (received_at) WHERE status = 'success';

-- ตัวอย่างคำสั่งดูข้อมูล (Query Tool ใน pgAdmin)
-- SELECT * FROM webcard ORDER BY serial_number;
-- SELECT * FROM scale_data ORDER BY id DESC LIMIT 20;
-- ผลของแต่ละรอบ พร้อมชื่อเครื่อง:
-- SELECT d.received_at, d.serial_number, w.name, w.location, d.user_id, d.start_weight, d.current_weight, d.dispensed
--   FROM scale_data d JOIN webcard w USING (serial_number)
--  WHERE d.status = 'success' ORDER BY d.received_at DESC;
