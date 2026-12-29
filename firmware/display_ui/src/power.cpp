/*
 * Deep sleep / ปลุกด้วยปุ่ม
 *
 * ปุ่ม: ต่อขาหนึ่งเข้า PIN_WAKE_BUTTON (GPIO 33) อีกขาเข้า GND ไม่ต้องใช้ตัวต้านทาน
 *       (ใช้ pull-up ภายในของ ESP32 ทั้งตอนทำงานและตอนหลับ)
 * ปลุกด้วย ext0: ขาเป็น LOW (กดปุ่ม) -> ESP32 ตื่นแล้วเริ่ม setup() ใหม่
 *
 * ก่อนหลับ
 *   1. ปิด WiFi/MQTT (ให้ task ของ net ปิดเอง ไม่ไปแย่งใช้ WiFi จาก core อื่น)
 *   2. ปิดจอ + ไฟจอ (ล็อกขาไฟจอให้เป็น LOW ระหว่างหลับ)
 *   3. สั่ง HX711 power down (ล็อกขา SCK ให้เป็น HIGH ระหว่างหลับ)
 *   4. รอให้ปล่อยปุ่ม ไม่อย่างนั้นจะตื่นทันที
 */
#include "power.h"
#include "app_config.h"
#include "pins.h"
#include "display.h"
#include "scale.h"
#include "net.h"
#include <driver/gpio.h>
#include <driver/rtc_io.h>
#include <esp_sleep.h>

static bool woke_by_button = false;

void power_init()
{
  // รอบก่อนหลับไปเราล็อกขาบางขาไว้ ต้องปลดก่อนใช้งาน
  gpio_deep_sleep_hold_dis();
  rtc_gpio_hold_dis((gpio_num_t)PIN_TFT_BL);     // ไฟจอ: ปลดล็อก LOW จากตอนหลับ
  rtc_gpio_deinit((gpio_num_t)PIN_TFT_BL);       // กลับเป็นขาธรรมดา (display_init จะสั่ง HIGH เอง)
  gpio_hold_dis((gpio_num_t)PIN_HX711_SCK);
  rtc_gpio_deinit((gpio_num_t)PIN_WAKE_BUTTON);
  pinMode(PIN_WAKE_BUTTON, INPUT_PULLUP);

  woke_by_button = (esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_EXT0);
  Serial.printf("Wake reason: %s\n", woke_by_button ? "button" : "power on / reset");
}

bool power_woke_by_button() { return woke_by_button; }

void power_sleep_now()
{
  Serial.println("Going to deep sleep. Press the button to wake up.");

  net_stop(2000);          // ปิด MQTT + WiFi (รอไม่เกิน 2 วินาที)
  display_sleep();         // ปิดจอ + ไฟจอ
  scale_power_down();      // HX711 กินไฟน้อยลงมาก

  // ถ้ายังกดปุ่มค้างอยู่ รอให้ปล่อยก่อน (ไม่เกิน 5 วินาที)
  uint32_t t0 = millis();
  while (digitalRead(PIN_WAKE_BUTTON) == LOW && millis() - t0 < 5000) delay(10);
  delay(50);

  rtc_gpio_init((gpio_num_t)PIN_WAKE_BUTTON);
  rtc_gpio_set_direction((gpio_num_t)PIN_WAKE_BUTTON, RTC_GPIO_MODE_INPUT_ONLY);
  rtc_gpio_pullup_en((gpio_num_t)PIN_WAKE_BUTTON);
  rtc_gpio_pulldown_dis((gpio_num_t)PIN_WAKE_BUTTON);
  esp_sleep_enable_ext0_wakeup((gpio_num_t)PIN_WAKE_BUTTON, 0);   // 0 = ตื่นเมื่อขาเป็น LOW
  esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON); // เลี้ยงไฟ RTC IO ไว้ ขาไฟจอจะค้าง LOW

  gpio_deep_sleep_hold_en();   // ให้ขาที่ล็อกไว้ (ไฟจอ, SCK ของ HX711) คงค่าระหว่างหลับ
  Serial.flush();
  esp_deep_sleep_start();
}
