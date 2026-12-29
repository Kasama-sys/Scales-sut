#pragma once
#include <Arduino.h>

// หน้าจอ 3 หน้า: ตั้งค่า -> กำลังจ่าย -> เสร็จ (ส่ง success แล้วหลับ)
enum class UiScreen { SETUP = 0, RUNNING, DONE };

// ข้อมูลของการชั่ง 1 รอบ (หน่วยกรัม)
#define USER_ID_MAX 10   // user_id: ตัวเลข 1-10 หลัก (ผู้ใช้กรอกในหน้า Setup)

struct Session {
  char     user_id[USER_ID_MAX + 1] = "";   // ผู้ใช้ที่ชั่งรอบนี้ ส่งเป็น "user_id" (ข้อความ เก็บเลข 0 นำหน้าได้)
  float    input_g = 0;        // Input: ปริมาณที่ต้องจ่าย (ผู้ใช้กรอก)
  float    weight_g = 0;       // Weight: น้ำหนักถุงจาก load cell ตอนกด START = start_weight
  float    raw_g = 0;          // Raw: ค่าล่าสุดจาก load cell = current_weight
  float    value_g = 0;        // Value: จ่ายออกไปแล้ว = Weight - Raw
  uint32_t start_ms = 0;
  uint32_t end_ms = 0;
  bool     auto_stopped = false;   // true = จบเองเพราะ Value >= Input, false = กด STOP
};

void ui_init(uint32_t serial_number);       // สร้างทุกหน้า (เรียกหลัง display_init)
void ui_update();                    // อัปเดตตัวเลขบนจอ (เรียกทุก ~100 ms)
void ui_set_wifi(bool connected);
void ui_set_done_message(const char *msg);   // ข้อความในหน้า DONE เช่น "Result sent"

UiScreen       ui_screen();
const Session &ui_session();
