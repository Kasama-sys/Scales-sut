#pragma once
#include <Arduino.h>
#include "app_config.h"

// อ่าน HX711 แบบไม่รอ (non-blocking) + เฉลี่ย + ตรวจว่าค่านิ่ง

void  scale_init();
void  scale_update();   // เรียกบ่อยๆ ใน loop
bool  scale_ok();       // HX711 ยังส่งค่ามาอยู่
bool  scale_stable();   // ค่านิ่งแล้ว (SD ของ 10 ค่าล่าสุดไม่เกิน SCALE_STABLE_SD_G)
float scale_grams();    // น้ำหนักบน load cell (กรัม, ค่าเฉลี่ย)
void  scale_power_down();   // ปิด HX711 ก่อนเข้า deep sleep

#if SCALE_SIMULATE
void scale_sim_set(float grams);                       // กระโดดไปที่น้ำหนักนี้ทันที
void scale_sim_goto(float target_g, float rate_g_per_s); // ค่อยๆ เปลี่ยนไปหาน้ำหนักนี้
#endif
