/*
 * ตั้งค่าจอ + touch + LVGL 8
 * รองรับ 2 จอ เลือกที่ TFT_DRIVER ใน platformio.ini (ค่าของแต่ละจออยู่ใน include/app_config.h)
 *   9342 = จอ 2.8" 320x240 ที่ใช้อยู่ (ILI9342, ตั้งค่าเดียวกับโปรเจกต์ farm / Cal-main)
 *   9488 = จอ 3.5" 480x320 (SPI รับสี 18-bit, Arduino_GFX แปลงจาก 16-bit ให้เอง)
 * มาจาก tftconfix.cpp ของโปรเจกต์ Smart-Home (ตัดส่วน RFID / spiMutex ออก)
 */
#include "display.h"
#include "pins.h"
#include "app_config.h"
#include "touch.hpp"
#include <Arduino_GFX_Library.h>
#include <lvgl.h>
#include <driver/gpio.h>
#include <driver/rtc_io.h>

// จอไม่ต้องส่งข้อมูลกลับ จึงไม่ใช้ขา MISO (เหมือน farm) ขา MISO ให้ touch ใช้คนเดียว
static Arduino_DataBus *bus = new Arduino_ESP32SPI(PIN_TFT_DC, PIN_TFT_CS, PIN_SPI_SCK, PIN_SPI_MOSI, GFX_NOT_DEFINED);
#if TFT_DRIVER == 9488
static Arduino_GFX *gfx = new Arduino_ILI9488_18bit(bus, PIN_TFT_RST, TFT_ROTATION, false /* IPS */);
#else
static Arduino_GFX *gfx = new Arduino_ILI9342(bus, PIN_TFT_RST, TFT_ROTATION, false /* IPS */);
#endif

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
#if TOUCH_DEBUG
    static uint32_t last_print = 0;     // พิมพ์พิกัดที่แตะ ไม่เกิน 5 ครั้ง/วินาที
    if (millis() - last_print > 200) {
      last_print = millis();
      Serial.printf("touch x=%d y=%d\n", touch_last_x, touch_last_y);
    }
#endif
  } else {
    data->state = LV_INDEV_STATE_REL;
  }
}

bool display_init()
{
  if (!gfx->begin(TFT_SPI_HZ)) {
    Serial.println("gfx->begin() failed!");
    return false;
  }
  gfx->setRotation(TFT_ROTATION);  // แนวนอน (ตั้งตามรุ่นจอใน app_config.h)
  gfx->invertDisplay(TFT_INVERT_COLORS ? true : false);  // แก้สีกลับด้าน (ตั้งใน app_config.h)
#ifdef TFT_MADCTL
  // สั่งทิศทางภาพเอง (Arduino_GFX จาก registry กับจาก GitHub ตั้ง ILI9342 ไม่เหมือนกัน ภาพเลยกลับด้าน)
  bus->beginWrite();
  bus->writeC8D8(0x36, TFT_MADCTL);
  bus->endWrite();
#endif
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

void display_sleep()
{
  gfx->displayOff();                              // จอเข้าโหมดหลับ (SLPIN)
  digitalWrite(PIN_TFT_BL, LOW);                  // ดับไฟจอ

  // GPIO 32 เป็นขา RTC: ตอน deep sleep ต้องสั่งผ่าน RTC IO ถึงจะค้าง LOW ได้แน่นอน
  gpio_num_t bl = (gpio_num_t)PIN_TFT_BL;
  rtc_gpio_init(bl);
  rtc_gpio_set_direction(bl, RTC_GPIO_MODE_OUTPUT_ONLY);
  rtc_gpio_pullup_dis(bl);
  rtc_gpio_set_level(bl, 0);
  rtc_gpio_hold_en(bl);
  Serial.printf("TFT backlight (GPIO %d) held LOW for deep sleep\n", PIN_TFT_BL);
}
