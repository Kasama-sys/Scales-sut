/*
 * เครื่องชั่ง (Scale Firmware) - ขั้นที่ 1: แสดงน้ำหนักเป็นกรัม
 * บอร์ด  : ESP32 (ESP32 Dev Module)
 * ADC    : HX711 (ไลบรารี "HX711" by Bogdan Necula — ตัวเดียวกับ firmware calib)
 * Sensor : Load cell 10 kg แบบแท่ง
 *
 * การต่อสาย (เหมือน firmware calib เดิม)
 *   HX711 VCC -> 3.3V
 *   HX711 GND -> GND
 *   HX711 DT  -> GPIO 26   (ย้ายจาก 27 เพราะชนกับ touch T_CS ของจอ)
 *   HX711 SCK -> GPIO 14
 *
 * วิธีใช้
 *   ใช้คู่กับโปรแกรม tools/scale_gui.py (หรือเปิด Serial Monitor ที่ 115200 baud ก็ได้)
 *
 * ข้อความที่บอร์ดส่งออก (บรรทัดละ 1 ข้อความ, ทุก 0.5 วินาที)
 *   W,<กรัม>,<raw>     เช่น  W,1000.3,234290
 *   OK,TARE            ตั้งศูนย์แล้ว
 *   OK,ZERO            กลับไปใช้ศูนย์จากค่า cal แล้ว
 *   ERR,<เหตุผล>       เช่น  ERR,NO_DATA (HX711 ไม่ตอบ)
 *   READY              บอร์ดเพิ่งเปิด
 *
 * คำสั่งที่ส่งเข้าบอร์ด (พิมพ์แล้วกด Enter)
 *   T  = Tare ตั้งศูนย์ที่น้ำหนักตอนนี้ (เช่น หักน้ำหนักตะขอ/ถุงเปล่า)
 *   Z  = กลับไปใช้ศูนย์จากค่า calibration (ยกเลิก Tare)
 *
 * ค่า calibration มาจาก results/calibration.json (cal วันที่ 2026-11-14, 0-2000 g)
 * ใช้ได้กับ load cell + HX711 + ตัวยึดชุดนี้เท่านั้น
 * ถ้าเปลี่ยนชิ้นส่วนหรือถอดตัวยึด ต้อง cal ใหม่ด้วย firmware/loadcell_calib
 */

#include <Arduino.h>
#include "HX711.h"

// ---------- ขาที่ต่อ ----------
const int PIN_DT  = 26;
const int PIN_SCK = 14;

// ---------- ค่า calibration ----------
// สมการ: กรัม = (raw - OFFSET) / SCALE
const float CAL_SCALE  = 214.8748;  // ค่า raw ที่เพิ่มขึ้นต่อ 1 กรัม
const float CAL_OFFSET = 19411.48;  // ค่า raw ตอนไม่มีน้ำหนัก (0 g)

// ---------- การตั้งค่าอื่นๆ ----------
const int      AVG_COUNT      = 10;   // เฉลี่ยค่าล่าสุด 10 ค่า (HX711 อ่านได้ ~10 ค่า/วินาที = ~1 วินาที)
const uint32_t PRINT_EVERY_MS = 500;  // พิมพ์น้ำหนักทุก 0.5 วินาที
const uint32_t NO_DATA_MS     = 2000; // ถ้าไม่ได้ค่าจาก HX711 นานเกินนี้ = มีปัญหา

HX711 hx;

// กล่องเก็บค่า raw ล่าสุด (เอาไว้เฉลี่ยให้ตัวเลขนิ่ง)
long rawBuf[AVG_COUNT];
int  rawCount = 0;   // ตอนนี้มีค่าในกล่องกี่ค่า
int  rawIndex = 0;   // ช่องถัดไปที่จะเขียนทับ

float zeroRaw = CAL_OFFSET;  // ค่า raw ที่ถือว่าเป็น 0 g (เปลี่ยนได้ด้วยคำสั่ง T)

uint32_t lastPrint = 0;
uint32_t lastData  = 0;
String   lineBuf;

// ---------- อ่านค่าใหม่จาก HX711 ใส่กล่อง (ไม่รอ ถ้ายังไม่พร้อมก็ข้ามไป) ----------
void collectRaw() {
  if (!hx.is_ready()) return;
  rawBuf[rawIndex] = hx.read();
  rawIndex = (rawIndex + 1) % AVG_COUNT;
  if (rawCount < AVG_COUNT) rawCount++;
  lastData = millis();
}

// ---------- ค่าเฉลี่ย raw ในกล่อง ----------
float averageRaw() {
  if (rawCount == 0) return zeroRaw;
  double sum = 0;
  for (int i = 0; i < rawCount; i++) sum += rawBuf[i];
  return sum / rawCount;
}

// ---------- แปลง raw เป็นกรัม ----------
float rawToGrams(float raw) {
  return (raw - zeroRaw) / CAL_SCALE;
}

// ---------- รับคำสั่งจาก Serial Monitor ----------
void handleCommand(String cmd) {
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  if (cmd == "T") {
    if (rawCount < AVG_COUNT) {
      Serial.println("ERR,NOT_READY");   // ยังเก็บค่าไม่ครบ รอสักครู่แล้วลองใหม่
      return;
    }
    zeroRaw = averageRaw();
    Serial.println("OK,TARE");           // น้ำหนักตอนนี้ = 0 g
  } else if (cmd == "Z") {
    zeroRaw = CAL_OFFSET;
    Serial.println("OK,ZERO");           // ใช้ศูนย์จากค่า calibration
  } else {
    Serial.println("ERR,UNKNOWN_CMD");   // ใช้ได้แค่ T หรือ Z
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);
  hx.begin(PIN_DT, PIN_SCK);  // channel A, gain 128 (เหมือนตอน cal)
  lastData = millis();
  Serial.println("READY");
}

void loop() {
  // 1) อ่านคำสั่งที่พิมพ์มา
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      handleCommand(lineBuf);
      lineBuf = "";
    } else if (lineBuf.length() < 16) {
      lineBuf += c;
    }
  }

  // 2) เก็บค่าจาก HX711
  collectRaw();

  // 3) พิมพ์น้ำหนักทุก 0.5 วินาที
  if (millis() - lastPrint >= PRINT_EVERY_MS) {
    lastPrint = millis();

    if (millis() - lastData > NO_DATA_MS) {
      Serial.println("ERR,NO_DATA");     // ไม่ได้ค่าจาก HX711 (เช็กสาย DT/SCK และไฟเลี้ยง)
    } else if (rawCount > 0) {
      float raw = averageRaw();
      Serial.printf("W,%.1f,%.0f\n", rawToGrams(raw), raw);
    }
  }
}
