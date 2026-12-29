/*
 * Touch XPT2046 (จอสัมผัสแบบกด)
 * มาจากโปรเจกต์ Smart-Home (ตัดส่วน capacitive ที่ไม่ได้ใช้ออก)
 * ค่า touch_map_* คือค่าปรับตำแหน่งการแตะที่เคย calibrate ไว้กับจอตัวนี้แล้ว
 */
#include "touch.hpp"
#include "pins.h"
#include "app_config.h"
#include <SPI.h>
#include <XPT2046_Touchscreen.h>

#define TOUCH_XPT2046_ROTATION 0
#define TOUCH_XPT2046_SAMPLES  50

// ค่าปรับตำแหน่งการแตะ (จาก Arduino_GFX Example - TouchCalibration)
// ค่าอยู่ใน include/app_config.h (ชุดเดียวกับโปรเจกต์ farm)
static bool    touch_swap_xy = TOUCH_SWAP_XY;
static int16_t touch_map_x1 = TOUCH_MAP_X1;
static int16_t touch_map_x2 = TOUCH_MAP_X2;
static int16_t touch_map_y1 = TOUCH_MAP_Y1;
static int16_t touch_map_y2 = TOUCH_MAP_Y2;

static int16_t touch_max_x = 319, touch_max_y = 239;
static int16_t touch_raw_x = 0, touch_raw_y = 0;
int16_t touch_last_x = 0, touch_last_y = 0;

static XPT2046_Touchscreen ts(PIN_TOUCH_CS);

void touch_init(int16_t w, int16_t h, uint8_t r)
{
  (void)r;
  touch_max_x = w - 1;
  touch_max_y = h - 1;
  SPI.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_TOUCH_CS);
  ts.begin();
  ts.setRotation(TOUCH_XPT2046_ROTATION);
}

bool touch_has_signal()
{
  return ts.tirqTouched();
}

// แปลงค่าดิบจาก XPT2046 เป็นพิกัดบนจอ (0..319, 0..239)
static void translate_touch_raw()
{
  if (touch_swap_xy) {
    touch_last_x = map(touch_raw_y, touch_map_x1, touch_map_x2, 0, touch_max_x);
    touch_last_y = map(touch_raw_x, touch_map_y1, touch_map_y2, 0, touch_max_y);
  } else {
    touch_last_x = map(touch_raw_x, touch_map_x1, touch_map_x2, 0, touch_max_x);
    touch_last_y = map(touch_raw_y, touch_map_y1, touch_map_y2, 0, touch_max_y);
  }
  touch_last_x = constrain(touch_last_x, 0, touch_max_x);
  touch_last_y = constrain(touch_last_y, 0, touch_max_y);
}

bool touch_touched()
{
  if (!ts.touched()) return false;

  // อ่านหลายครั้ง เลือกจุดที่กดแรงที่สุด (แม่นกว่า)
  TS_Point p = ts.getPoint();
  touch_raw_x = p.x;
  touch_raw_y = p.y;
  int max_z = p.z;
  int count = 0;
  while (ts.touched() && count < TOUCH_XPT2046_SAMPLES) {
    count++;
    TS_Point q = ts.getPoint();
    if (q.z > max_z) {
      touch_raw_x = q.x;
      touch_raw_y = q.y;
      max_z = q.z;
    }
  }
  translate_touch_raw();
#if TOUCH_DEBUG
  static uint32_t last_print = 0;   // ค่าดิบจาก XPT2046 (ปกติ ~200..3900 และต้องเปลี่ยนตามจุดที่แตะ)
  if (millis() - last_print > 200) {
    last_print = millis();
    Serial.printf("touch raw x=%d y=%d z=%d samples=%d\n", touch_raw_x, touch_raw_y, max_z, count);
  }
#endif
  return true;
}

bool touch_released()
{
  return true;
}
