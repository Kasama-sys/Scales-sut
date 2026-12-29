/*
 * ตั้งค่าจอ ILI9341 + touch + LVGL 8
 * มาจาก tftconfix.cpp ของโปรเจกต์ Smart-Home (ตัดส่วน RFID / spiMutex ออก)
 */
#include "display.h"
#include "pins.h"
#include "touch.hpp"
#include <Arduino_GFX_Library.h>
#include <lvgl.h>

// จอ: ใช้ไดรเวอร์ ILI9342 แบบเดียวกับ Smart-Home (เคยใช้กับจอนี้แล้วขึ้นถูก)
static Arduino_DataBus *bus = new Arduino_ESP32SPI(PIN_TFT_DC, PIN_TFT_CS, PIN_SPI_SCK, PIN_SPI_MOSI, PIN_SPI_MISO);
static Arduino_GFX *gfx = new Arduino_ILI9341(bus, PIN_TFT_RST, 1 /* rotation */, false /* IPS */);

static uint32_t screenWidth = 320;
static uint32_t screenHeight = 240;
static lv_disp_draw_buf_t draw_buf;
static lv_color_t *disp_draw_buf;
static lv_disp_drv_t disp_drv;
static lv_indev_drv_t indev_drv;

// LVGL ส่งภาพที่วาดเสร็จมา -> ส่งต่อให้จอ
static void my_disp_flush(lv_disp_drv_t *disp, const lv_area_t *area, lv_color_t *color_p)
{
  uint32_t w = area->x2 - area->x1 + 1;
  uint32_t h = area->y2 - area->y1 + 1;
#if (LV_COLOR_16_SWAP != 0)
  gfx->draw16bitBeRGBBitmap(area->x1, area->y1, (uint16_t *)&color_p->full, w, h);
#else
  gfx->draw16bitRGBBitmap(area->x1, area->y1, (uint16_t *)&color_p->full, w, h);
#endif
  lv_disp_flush_ready(disp);
}

// LVGL ถามว่ามีการแตะไหม -> อ่านจาก XPT2046
static void my_touchpad_read(lv_indev_drv_t *indev, lv_indev_data_t *data)
{
  if (touch_has_signal() && touch_touched()) {
    data->state = LV_INDEV_STATE_PR;
    data->point.x = touch_last_x;
    data->point.y = touch_last_y;
  } else {
    data->state = LV_INDEV_STATE_REL;
  }
}

bool display_init()
{
  if (!gfx->begin()) {
    Serial.println("gfx->begin() failed!");
    return false;
  }
  gfx->setRotation(4);  // แนวนอน (ค่าเดียวกับ Smart-Home)
  gfx->fillScreen(0x0000);

  pinMode(PIN_TFT_BL, OUTPUT);
  digitalWrite(PIN_TFT_BL, HIGH);

  touch_init(gfx->width(), gfx->height(), gfx->getRotation());
  lv_init();

  screenWidth = gfx->width();
  screenHeight = gfx->height();

  // บัฟเฟอร์วาดจอ 40 แถว (ประหยัด RAM)
  uint32_t bufSize = screenWidth * 40;
  disp_draw_buf = (lv_color_t *)heap_caps_malloc(sizeof(lv_color_t) * bufSize, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  if (!disp_draw_buf) {
    Serial.println("LVGL draw buffer allocate failed!");
    return false;
  }
  lv_disp_draw_buf_init(&draw_buf, disp_draw_buf, NULL, bufSize);

  lv_disp_drv_init(&disp_drv);
  disp_drv.hor_res = screenWidth;
  disp_drv.ver_res = screenHeight;
  disp_drv.flush_cb = my_disp_flush;
  disp_drv.draw_buf = &draw_buf;
  lv_disp_drv_register(&disp_drv);

  lv_indev_drv_init(&indev_drv);
  indev_drv.type = LV_INDEV_TYPE_POINTER;
  indev_drv.read_cb = my_touchpad_read;
  lv_indev_drv_register(&indev_drv);

  Serial.printf("Display ready %ux%u\n", screenWidth, screenHeight);
  return true;
}

void display_loop()
{
  lv_timer_handler();
}
