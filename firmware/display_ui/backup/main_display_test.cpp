/*
 * จอเครื่องชั่ง - ขั้นที่ 1: ทดสอบจอ + touch
 *
 * สิ่งที่ควรเห็นบนจอ:
 *   - หัวข้อ "Display test"
 *   - ตัวเลขใหญ่ "0 g" (ตอนนี้เป็นค่าปลอม ยังไม่ต่อเครื่องชั่ง)
 *   - ปุ่ม "Tap me" กดแล้วตัวนับเพิ่ม
 *   - แตะที่ไหนก็ได้ จะขึ้นพิกัด x,y ด้านล่าง (เอาไว้เช็กว่าแตะตรงจุด)
 *
 * ถ้าผ่านขั้นนี้แล้ว จะเปลี่ยนไปใช้หน้าจอจาก EEZ Studio แทน (ui_init)
 */
#include <Arduino.h>
#include <lvgl.h>
#include "display.h"
#include "touch.hpp"

static lv_obj_t *lbl_count;
static lv_obj_t *lbl_touch;
static int tap_count = 0;

static void on_tap(lv_event_t *e)
{
  tap_count++;
  lv_label_set_text_fmt(lbl_count, "Tapped: %d", tap_count);
}

static void build_test_screen()
{
  lv_obj_t *scr = lv_scr_act();

  lv_obj_t *title = lv_label_create(scr);
  lv_obj_set_style_text_font(title, &lv_font_montserrat_20, 0);
  lv_label_set_text(title, "Display test");
  lv_obj_align(title, LV_ALIGN_TOP_MID, 0, 8);

  lv_obj_t *weight = lv_label_create(scr);
  lv_obj_set_style_text_font(weight, &lv_font_montserrat_48, 0);
  lv_label_set_text(weight, "0.0 g");
  lv_obj_align(weight, LV_ALIGN_CENTER, 0, -25);

  lv_obj_t *btn = lv_btn_create(scr);
  lv_obj_set_size(btn, 140, 50);
  lv_obj_align(btn, LV_ALIGN_CENTER, 0, 45);
  lv_obj_add_event_cb(btn, on_tap, LV_EVENT_CLICKED, NULL);
  lv_obj_t *btn_lbl = lv_label_create(btn);
  lv_label_set_text(btn_lbl, "Tap me");
  lv_obj_center(btn_lbl);

  lbl_count = lv_label_create(scr);
  lv_label_set_text(lbl_count, "Tapped: 0");
  lv_obj_align(lbl_count, LV_ALIGN_BOTTOM_LEFT, 8, -8);

  lbl_touch = lv_label_create(scr);
  lv_label_set_text(lbl_touch, "touch: -");
  lv_obj_align(lbl_touch, LV_ALIGN_BOTTOM_RIGHT, -8, -8);
}

void setup()
{
  Serial.begin(115200);
  delay(300);
  Serial.println("Display UI starting...");

  if (!display_init()) {
    Serial.println("Display init failed");
    return;
  }
  build_test_screen();
}

void loop()
{
  display_loop();

  // แสดงพิกัดที่แตะล่าสุด ทุก 100 ms
  static uint32_t last = 0;
  if (lbl_touch && millis() - last > 100) {
    last = millis();
    lv_label_set_text_fmt(lbl_touch, "touch: %d,%d", touch_last_x, touch_last_y);
  }
  delay(5);
}
