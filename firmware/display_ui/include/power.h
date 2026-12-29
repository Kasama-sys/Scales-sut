#pragma once
#include <Arduino.h>

// Deep sleep + ปุ่มปลุก (ต่อระหว่าง PIN_WAKE_BUTTON กับ GND)
//
// ทุกครั้งที่ตื่น ESP32 จะเริ่มใหม่ตั้งแต่ setup() (เหมือนกดรีเซ็ต) แล้วเข้าหน้า Setup

void power_init();            // เรียกต้น setup(): ปลดการล็อกขาจากรอบก่อน + ดูว่าตื่นเพราะอะไร
bool power_woke_by_button();  // true = ตื่นเพราะกดปุ่ม, false = เพิ่งเสียบไฟ / กดรีเซ็ต
void power_sleep_now();       // ปิดจอ, ปิด HX711, ปิด WiFi แล้วเข้า deep sleep (ไม่กลับมาจากฟังก์ชันนี้)
