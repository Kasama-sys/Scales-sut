/*
 * เครื่องชั่ง: ESP32 + TFT + touch XPT2046 + LVGL 8.4 + HX711 + MQTT + deep sleep
 *
 * วงจรการทำงาน
 *   [deep sleep] --กดปุ่ม--> Setup (กรอก Input, Weight) --START--> Weighing
 *       ^                       |                                    | ส่ง "progress" ทุก 1 วินาที
 *       |                       | ไม่มีใครแตะจอ 3 นาที                | STOP หรือ Value >= Input
 *       +-----------------------+                                    v
 *       +------------------------------------------------- Done: ส่ง "success" แล้วหลับ
 *
 * MQTT topic: elex/<serial_number>   (serial_number = เลขสุ่ม 8 หลักประจำเครื่อง แสดงที่มุมขวาบนของจอ "SN ...")
 * ทดสอบหน้าจอโดยไม่ต่อ HX711: ตั้ง -D SCALE_SIMULATE=1 ใน platformio.ini
 * ค่าตั้งค่าทั้งหมดอยู่ใน include/app_config.h, WiFi/broker อยู่ใน include/secrets.h
 */
#include <Arduino.h>
#include <lvgl.h>
#include "app_config.h"
#include "display.h"
#include "scale.h"
#include "ui.h"
#include "net.h"
#include "telemetry.h"
#include "serial_number.h"
#include "power.h"

static uint32_t serial_number = 0;

// หน้า Done: ส่ง success -> รอให้ส่งออก -> แสดงผล 3 วินาที -> หลับ
static void handle_done()
{
  enum Phase { SEND, WAIT_SENT, SHOW };
  static Phase    phase = SEND;
  static uint32_t t0 = 0;
  static bool     sent = false;

  switch (phase) {
    case SEND:
      sent = false;
      if (telemetry_send_success()) {
        ui_set_done_message(net_mqtt_ok() ? "Sending result..." : "Connecting to send result...");
        phase = WAIT_SENT;
      } else {
        phase = SHOW;
      }
      t0 = millis();
      break;

    case WAIT_SENT:
      if (net_pending() == 0) {
        sent = true;
        phase = SHOW;
        t0 = millis();
      } else if (millis() - t0 > SUCCESS_SEND_TIMEOUT_MS) {
        phase = SHOW;
        t0 = millis();
      }
      if (phase == SHOW) {
        ui_set_done_message(sent ? LV_SYMBOL_OK "  Result sent. Going to sleep..."
                                 : LV_SYMBOL_WARNING "  Offline - will send on next wake-up. Sleeping...");
      }
      break;

    case SHOW:
      if (millis() - t0 > DONE_SHOW_MS) {
        if (!sent) telemetry_keep_unsent();
        delay(300);                 // ให้ข้อมูลชุดสุดท้ายออกจากบอร์ดไปจริงๆ
        power_sleep_now();          // ไม่กลับมาที่นี่อีก
      }
      break;
  }
}

void setup()
{
  Serial.begin(115200);
  delay(200);
  power_init();
  serial_number = serial_number_get();
  Serial.printf("Scale starting... serial_number %08lu\n", (unsigned long)serial_number);

  if (!display_init()) {
    Serial.println("Display init failed");
  }
  scale_init();
  ui_init(serial_number);
  ui_set_wifi(false);   // ไอคอน WiFi เป็นสีขาวเมื่อต่อ MQTT ได้
  net_start(serial_number);    // WiFi + MQTT ทำงานใน task แยก
  telemetry_init(serial_number);
}

void loop()
{
  scale_update();               // เก็บค่าจาก HX711 (ไม่รอ)

  static uint32_t last_ui = 0;
  if (millis() - last_ui >= 100) {   // อัปเดตตัวเลขบนจอ 10 ครั้ง/วินาที
    last_ui = millis();
    ui_update();
  }

  telemetry_tick();             // ส่ง "progress" ตอนหน้า Weighing

  static bool last_online = false;   // อัปเดตไอคอน WiFi เมื่อสถานะ MQTT เปลี่ยน
  if (net_mqtt_ok() != last_online) {
    last_online = net_mqtt_ok();
    ui_set_wifi(last_online);
  }

  if (ui_screen() == UiScreen::DONE) {
    handle_done();
  } else if (ui_screen() == UiScreen::SETUP && lv_disp_get_inactive_time(NULL) > SETUP_IDLE_SLEEP_MS) {
    Serial.println("Setup idle, going to sleep");
    power_sleep_now();          // ไม่มีใครใช้งาน -> กลับไปหลับ
  }

  display_loop();               // ให้ LVGL วาดจอ/รับการแตะ
  delay(5);
}
