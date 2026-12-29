/*
 * เครื่องชั่ง HX711 (ใช้ไลบรารี "HX711" by Bogdan Necula ตัวเดียวกับ firmware/scale)
 * ค่า calibration อยู่ใน include/app_config.h
 */
#include "scale.h"
#include "pins.h"
#include <math.h>
#include <driver/gpio.h>

#if !SCALE_SIMULATE
#include <HX711.h>
static HX711 hx;
#endif

static float    buf[SCALE_AVG_COUNT];
static int      count = 0;
static int      idx = 0;
static uint32_t last_data_ms = 0;
static long     last_raw = 0;

static void push_sample(float grams)
{
  buf[idx] = grams;
  idx = (idx + 1) % SCALE_AVG_COUNT;
  if (count < SCALE_AVG_COUNT) count++;
  last_data_ms = millis();
}

#if SCALE_SIMULATE
static float    sim_g = SIM_BAG_G;
static float    sim_target = SIM_BAG_G;
static float    sim_rate = 0;
static uint32_t sim_last = 0;

void scale_sim_set(float grams)
{
  sim_g = sim_target = grams;
  sim_rate = 0;
  count = 0;  // ล้างค่าเฉลี่ยเก่า ให้เหมือนเพิ่งแขวนของใหม่
}

void scale_sim_goto(float target_g, float rate_g_per_s)
{
  sim_target = target_g;
  sim_rate = rate_g_per_s;
}
#endif

void scale_init()
{
#if SCALE_SIMULATE
  Serial.println("Scale: SIMULATION mode (no HX711)");
#else
  gpio_hold_dis((gpio_num_t)PIN_HX711_SCK);  // ปลดล็อกขา SCK ที่ค้างไว้ตอนหลับ
  hx.begin(PIN_HX711_DT, PIN_HX711_SCK);  // channel A, gain 128 (เหมือนตอน cal)
  hx.power_up();
  Serial.println("Scale: HX711 started");
#endif
  last_data_ms = millis();
}

void scale_update()
{
#if SCALE_DEBUG
  static uint32_t last_print = 0;
  if (millis() - last_print >= 500) {
    last_print = millis();
    if (scale_ok()) Serial.printf("W,%.1f,%ld,%s\n", scale_grams(), last_raw, scale_stable() ? "stable" : "settling");
    else            Serial.println("ERR,NO_DATA (check HX711 DT=26 SCK=14 and 3V3)");
  }
#endif
#if SCALE_SIMULATE
  uint32_t now = millis();
  if (now - sim_last < 100) return;       // จำลอง 10 ค่า/วินาที เหมือน HX711
  float dt = (now - sim_last) / 1000.0f;
  sim_last = now;
  if (dt > 1.0f) dt = 0.1f;
  float step = sim_rate * dt;
  if (sim_g < sim_target) sim_g = fminf(sim_target, sim_g + step);
  else                    sim_g = fmaxf(sim_target, sim_g - step);
  push_sample(sim_g + random(-3, 4) / 10.0f);  // สัญญาณรบกวน ±0.3 g (ใกล้กับ load cell จริง RMSE 0.35 g)
#else
  if (!hx.is_ready()) return;             // ยังไม่มีค่าใหม่ ไม่รอ
  long raw = hx.read();
  last_raw = raw;
  push_sample((raw - CAL_OFFSET) / CAL_SCALE);
#endif

}

bool scale_ok()
{
  return count > 0 && (millis() - last_data_ms) < SCALE_NO_DATA_MS;
}

float scale_grams()
{
  if (count == 0) return 0;
  float sum = 0;
  for (int i = 0; i < count; i++) sum += buf[i];
  return sum / count;
}

// นิ่ง = ส่วนเบี่ยงเบนมาตรฐานของ 10 ค่าล่าสุด (~1 วินาที) ไม่เกิน SCALE_STABLE_SD_G
bool scale_stable()
{
  if (!scale_ok() || count < SCALE_AVG_COUNT) return false;
  float mean = scale_grams();
  float var = 0;
  for (int i = 0; i < count; i++) var += (buf[i] - mean) * (buf[i] - mean);
  return sqrtf(var / count) <= SCALE_STABLE_SD_G;
}

void scale_power_down()
{
#if !SCALE_SIMULATE
  hx.power_down();                              // SCK = HIGH นานกว่า 60 us -> HX711 หลับ
  gpio_hold_en((gpio_num_t)PIN_HX711_SCK);      // ค้าง SCK ไว้ที่ HIGH ระหว่าง deep sleep
#endif
}
