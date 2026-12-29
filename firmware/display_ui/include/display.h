#pragma once
#include <Arduino.h>

// เริ่มจอ + touch + LVGL (เรียกครั้งเดียวใน setup)
bool display_init();

// ให้ LVGL วาดจอ/รับการแตะ (เรียกบ่อยๆ ใน loop ทุก ~5-10 ms)
void display_loop();

// ปิดจอ + ไฟจอ ก่อนเข้า deep sleep (ล็อกขาไฟจอให้ดับระหว่างหลับ)
void display_sleep();
