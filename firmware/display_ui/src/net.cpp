/*
 * WiFi + MQTT (ไลบรารี PubSubClient)
 *
 * ทำงานใน FreeRTOS task แยกบน core 0 เพราะตอนต่อ broker ไม่ได้ connect() จะรอหลายวินาที
 * ถ้าทำใน loop() จอจะค้าง ส่วน loop() (core 1) แค่ฝากข้อความไว้ในคิวผ่าน net_publish()
 *
 * topic   = MQTT_TOPIC_PREFIX + serial_number  เช่น "elex/48213907"
 * client  = "scale-" + serial_number
 * ค่าที่ต้องกรอก (WiFi, broker) อยู่ใน include/secrets.h
 */
#include "net.h"
#include "app_config.h"
#include "secrets.h"
#include <WiFi.h>
#include <PubSubClient.h>
#include <string.h>

struct NetMsg { char json[NET_MSG_MAX]; };

static WiFiClient     wifi_client;
static PubSubClient   mqtt(wifi_client);
static QueueHandle_t  queue = NULL;
static volatile bool  wifi_ok = false;
static volatile bool  mqtt_ok = false;
static volatile bool  sending = false;        // กำลังส่งข้อความที่เพิ่งดึงออกจากคิว
static volatile bool  stop_request = false;
static volatile bool  stopped = false;
static char           topic[48];
static char           client_id[32];

static void net_task(void *arg)
{
  (void)arg;
  if (strcmp(WIFI_SSID, "CHANGE_ME") == 0 || strcmp(MQTT_HOST, "CHANGE_ME") == 0) {
    Serial.println("NET: set WIFI_SSID / WIFI_PASS / MQTT_HOST in include/secrets.h first");
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(NET_MSG_MAX + 64);   // ค่าเริ่มต้น 256 byte สั้นไปสำหรับ JSON + topic
  mqtt.setKeepAlive(30);
  mqtt.setSocketTimeout(3);

  uint32_t last_try = 0;
  bool     was_wifi = false;
  NetMsg   m;

  while (!stop_request) {
    wifi_ok = (WiFi.status() == WL_CONNECTED);
    if (wifi_ok != was_wifi) {
      was_wifi = wifi_ok;
      if (wifi_ok) Serial.printf("WiFi: connected, IP %s\n", WiFi.localIP().toString().c_str());
      else         Serial.println("WiFi: disconnected, retrying...");
    }

    if (!wifi_ok) {
      mqtt_ok = false;
    } else if (!mqtt.connected()) {
      mqtt_ok = false;
      if (last_try == 0 || millis() - last_try > MQTT_RETRY_MS) {
        last_try = millis();
        Serial.printf("MQTT: connecting to %s:%d as %s ...\n", MQTT_HOST, MQTT_PORT, client_id);
        if (mqtt.connect(client_id, MQTT_USER, MQTT_PASS)) {
          Serial.printf("MQTT: connected, publishing to %s\n", topic);
        } else {
          // rc: -4 timeout, -2 ต่อ host ไม่ได้, 4 user/pass ผิด, 5 ไม่มีสิทธิ์
          Serial.printf("MQTT: failed, rc=%d (retry in %d s)\n", mqtt.state(), MQTT_RETRY_MS / 1000);
        }
      }
    } else {
      mqtt_ok = true;
      mqtt.loop();
    }

    // ส่งข้อความที่ค้างในคิว (ถ้ายังไม่ได้ต่อ ข้อความจะรอในคิวไว้ก่อน)
    while (mqtt_ok && !stop_request && xQueuePeek(queue, &m, 0) == pdTRUE) {
      sending = true;
      bool ok = mqtt.publish(topic, m.json);
      if (ok) {
        xQueueReceive(queue, &m, 0);          // เอาออกจากคิวเมื่อส่งได้แล้วเท่านั้น
#if NET_DEBUG
        Serial.printf("MQTT -> %s %s\n", topic, m.json);
#endif
      } else {
        Serial.println("MQTT: publish failed, will retry");
        sending = false;
        break;
      }
      sending = false;
    }

    vTaskDelay(pdMS_TO_TICKS(20));
  }

  // ปิดทุกอย่างก่อน deep sleep
  if (mqtt.connected()) {
    mqtt.loop();
    mqtt.disconnect();
  }
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  mqtt_ok = false;
  wifi_ok = false;
  stopped = true;
  vTaskDelete(NULL);
}

void net_start(uint32_t serial_number)
{
  snprintf(topic, sizeof(topic), "%s%lu", MQTT_TOPIC_PREFIX, (unsigned long)serial_number);
  snprintf(client_id, sizeof(client_id), "scale-%lu", (unsigned long)serial_number);
  queue = xQueueCreate(NET_QUEUE_LEN, sizeof(NetMsg));
  xTaskCreatePinnedToCore(net_task, "net", 6144, NULL, 1, NULL, 0);
}

bool net_publish(const char *json)
{
  if (!queue || stop_request) return false;
  NetMsg m;
  strlcpy(m.json, json, sizeof(m.json));
  return xQueueSend(queue, &m, 0) == pdTRUE;
}

int net_pending()
{
  if (!queue) return 0;
  return (int)uxQueueMessagesWaiting(queue) + (sending ? 1 : 0);
}

void net_stop(uint32_t timeout_ms)
{
  if (!queue || stopped) return;
  stop_request = true;
  uint32_t t0 = millis();
  while (!stopped && millis() - t0 < timeout_ms) delay(10);
}

bool net_wifi_ok() { return wifi_ok; }
bool net_mqtt_ok() { return mqtt_ok; }
const char *net_topic() { return topic; }
