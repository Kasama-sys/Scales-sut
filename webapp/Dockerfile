# เว็บแอป (FastAPI) สำหรับ docker-compose.yml ที่โฟลเดอร์บน
# image นี้มีโค้ด + หน้าเว็บ React ที่ build แล้ว (frontend/dist) ครบในตัว
# ข้อมูล SQLite อยู่ที่ /data (volume) ส่วน .env ส่งเข้ามาตอนรันผ่าน env_file ของ compose (ไม่อยู่ใน image)
FROM python:3.12-slim

# tzdata: ให้เวลาในตาราง/ตัวกรองเป็นเวลาไทย (TZ=Asia/Bangkok)
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
ENV DB_PATH=/data/app.db
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "run.py"]
