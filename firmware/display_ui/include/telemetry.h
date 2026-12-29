#pragma once
#include <Arduino.h>

// ข้อความที่ส่งขึ้น MQTT (topic elex/<serial_number>)
//   {"serial_number":48213907,"status":"progress","start_weight":1050.0,"current_weight":876.6,"user_id":"6501234"}
//   {"serial_number":48213907,"status":"success", "start_weight":1050.0,"current_weight":550.2,"user_id":"6501234"}

void telemetry_init(uint32_t serial_number);   // เรียกใน setup(): ถ้ารอบก่อนส่ง success ไม่ทัน จะส่งซ้ำให้
void telemetry_tick();                  // เรียกใน loop(): ส่ง "progress" ทุก TELEMETRY_FAST_MS ตอนหน้า Weighing
bool telemetry_send_success();          // เรียกครั้งเดียวตอนจบรอบ (false = ฝากเข้าคิวไม่ได้)
void telemetry_keep_unsent();           // เรียกก่อนหลับถ้า success ยังส่งไม่ออก (เก็บไว้ส่งรอบหน้า)
