#include "serial_number.h"
#include <Preferences.h>
#include <esp_system.h>

uint32_t serial_number_get()
{
  static uint32_t cached = 0;
  if (cached) return cached;

  Preferences prefs;
  prefs.begin("scale", false);              // namespace "scale" ใน NVS
  // ชื่อ key ใน NVS ยังเป็น "tag_id" ตามเดิม เพื่อให้เครื่องที่มีเลขอยู่แล้วได้เลขเดิม (ห้ามเปลี่ยน)
  uint32_t sn = prefs.getUInt("tag_id", 0);
  if (sn < 10000000UL || sn > 99999999UL) {
    sn = 10000000UL + (esp_random() % 90000000UL);   // สุ่มจากฮาร์ดแวร์ของ ESP32
    prefs.putUInt("tag_id", sn);
    Serial.printf("serial_number: generated new %lu\n", (unsigned long)sn);
  }
  prefs.end();
  cached = sn;
  return sn;
}
