-- ย้ายข้อมูลเก่าจากตาราง scale_readings (แบบ 1 ตาราง) ไปตารางใหม่ webcard + scale_data
-- รันครั้งเดียวใน pgAdmin (Query Tool -> F5) หลัง Deploy flow ใหม่แล้ว (ตารางใหม่ต้องมีแล้ว)
-- รันซ้ำได้ไม่ซ้ำข้อมูล: ย้ายเฉพาะแถวที่เก่ากว่าข้อมูลแรกในตาราง scale_data
-- ตาราง scale_readings เดิมไม่ถูกลบ ตรวจแล้วค่อยลบเองด้วย  DROP TABLE scale_readings;
-- (ข้อมูลเก่าไม่มี user_id จะเป็นค่าว่าง)

BEGIN;

INSERT INTO webcard (serial_number, name)
SELECT DISTINCT tag_id, tag_id::text FROM scale_readings
ON CONFLICT (serial_number) DO NOTHING;

INSERT INTO scale_data (serial_number, user_id, received_at, saved_at, status, start_weight, current_weight, dispensed)
SELECT r.tag_id, NULL, r.received_at, r.saved_at, r.status, r.start_weight, r.current_weight,
       round((r.start_weight - r.current_weight)::numeric, 1)
FROM scale_readings r
WHERE r.received_at < (SELECT COALESCE(min(received_at), 'infinity') FROM scale_data)
ORDER BY r.id;

COMMIT;

-- ตรวจผล
SELECT (SELECT count(*) FROM scale_readings) AS old_rows,
       (SELECT count(*) FROM scale_data)     AS new_rows,
       (SELECT count(*) FROM webcard)        AS scales;
