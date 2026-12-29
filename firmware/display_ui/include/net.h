#pragma once
#include <Arduino.h>

// WiFi + MQTT ทำงานใน task แยก (core 0) จอจะไม่ค้างตอนกำลังต่อเน็ต

void net_start(uint32_t serial_number);   // เรียกครั้งเดียวใน setup(): topic = MQTT_TOPIC_PREFIX + serial_number
bool net_publish(const char *json);  // ฝากข้อความไว้ส่ง (คืน false ถ้าคิวเต็ม)
int  net_pending();                  // จำนวนข้อความที่ยังส่งไม่ออก (0 = ส่งหมดแล้ว)
bool net_wifi_ok();
bool net_mqtt_ok();
void net_stop(uint32_t timeout_ms);  // ปิด MQTT + WiFi ก่อนเข้า deep sleep
const char *net_topic();
