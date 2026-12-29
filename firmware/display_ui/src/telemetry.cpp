/*
 * ส่งข้อมูลขึ้น MQTT  topic: elex/<serial_number>
 *
 *   ระหว่างจ่าย (หน้า Weighing) ทุก 1 วินาที:
 *     {"serial_number":48213907,"status":"progress","start_weight":1050.0,"current_weight":876.6,"user_id":"6501234"}
 *   ตอนจบ (กด STOP หรือ Value >= Input) ครั้งเดียว:
 *     {"serial_number":48213907,"status":"success","start_weight":1050.0,"current_weight":550.2,"user_id":"6501234"}
 *
 *   start_weight   = Weight: น้ำหนักถุงที่ load cell อ่านได้ตอนกด START, กรัม
 *   current_weight = ค่าที่ load cell อ่านได้ตอนนั้น (Raw), กรัม
 *   user_id        = ผู้ใช้ที่กรอกในหน้า Setup (ตัวเลข 1-10 หลัก ส่งเป็นข้อความ)
 *
 * ถ้าส่ง "success" ไม่ออกก่อนหลับ (เน็ตหลุด) จะเก็บข้อความไว้ใน RTC memory
 * ซึ่งอยู่รอดระหว่าง deep sleep แล้วส่งซ้ำตอนตื่นรอบถัดไป
 */
#include "telemetry.h"
#include "app_config.h"
#include "net.h"
#include "scale.h"
#include "ui.h"

RTC_DATA_ATTR static char unsent_success[NET_MSG_MAX];   // อยู่รอดระหว่าง deep sleep (หายถ้าถอดไฟ)

static uint32_t sn = 0;   // serial_number ของเครื่องนี้
static char     last_success[NET_MSG_MAX];

static void build(char *json, size_t n, const char *status, const Session &s)
{
  // user_id มีแต่ตัวเลข (ช่องกรอกรับแค่ 0-9) จึงใส่ลง JSON ได้ตรงๆ
  snprintf(json, n, "{\"serial_number\":%lu,\"status\":\"%s\",\"start_weight\":%.1f,\"current_weight\":%.1f,\"user_id\":\"%s\"}",
           (unsigned long)sn, status, s.weight_g, s.raw_g, s.user_id);
}

void telemetry_init(uint32_t serial_number)
{
  sn = serial_number;
  last_success[0] = '\0';
  if (unsent_success[0]) {
    Serial.printf("MQTT: re-sending result from last time: %s\n", unsent_success);
    net_publish(unsent_success);
    unsent_success[0] = '\0';
  }
}

void telemetry_tick()
{
  static uint32_t last_ms = 0;
  if (ui_screen() != UiScreen::RUNNING) return;
  if (millis() - last_ms < TELEMETRY_FAST_MS) return;
  last_ms = millis();

  if (!scale_ok() || !net_mqtt_ok()) return;      // ค่าสดไม่ต้องเก็บรอ ถ้ายังไม่ได้ต่อก็ข้ามไป
  const Session &s = ui_session();
  char json[NET_MSG_MAX];
  build(json, sizeof(json), "progress", s);
  net_publish(json);
}

bool telemetry_send_success()
{
  const Session &s = ui_session();
  build(last_success, sizeof(last_success), "success", s);
  if (net_publish(last_success)) return true;
  Serial.println("MQTT: queue full, success message kept for next wake-up");
  return false;
}

void telemetry_keep_unsent()
{
  if (last_success[0]) strlcpy(unsent_success, last_success, sizeof(unsent_success));
}
