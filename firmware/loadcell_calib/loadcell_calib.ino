/*
 * Load Cell Calibration Firmware
 * Board  : ESP32 (ESP32 Dev Module)
 * ADC    : HX711 (library "HX711" by Bogdan Necula)
 * Sensor : Load cell 10 kg (bar type)
 *
 * Wiring
 *   HX711 VCC -> 3.3V
 *   HX711 GND -> GND
 *   HX711 DT  -> GPIO 26   (moved from 27: conflicts with the display touch T_CS)
 *   HX711 SCK -> GPIO 14
 *
 * Serial protocol (115200 baud, one command per line)
 *   PING        -> PONG
 *   R <n>       -> DATA,<mean>,<std>,<min>,<max>,<n>   (raw ADC counts, n = 1..200)
 *   LIVE ON     -> print "LIVE,<raw>" continuously (for wiring check in Serial Monitor)
 *   LIVE OFF    -> stop live output
 *   Errors      -> ERR,<reason>
 *
 * This firmware only reports RAW values. Conversion to grams is
 * computed on the PC by tools/analyze.py.
 */

#include <Arduino.h>
#include <limits.h>
#include "HX711.h"

const int PIN_DT  = 26;
const int PIN_SCK = 14;
const uint32_t BAUD = 115200;
const int MAX_SAMPLES = 200;
const uint32_t READ_TIMEOUT_MS = 1000;

HX711 hx;
bool liveMode = false;
String lineBuf;

// Wait for one conversion and return the raw 24-bit value.
bool readRaw(long &out) {
  uint32_t t0 = millis();
  while (!hx.is_ready()) {
    if (millis() - t0 > READ_TIMEOUT_MS) return false;
    delay(1);
  }
  out = hx.read();
  return true;
}

// Read n samples, report mean / std (Welford) / min / max.
void cmdRead(int n) {
  if (n < 1) n = 1;
  if (n > MAX_SAMPLES) n = MAX_SAMPLES;

  double mean = 0.0, m2 = 0.0;
  long vmin = LONG_MAX, vmax = LONG_MIN;

  for (int i = 1; i <= n; i++) {
    long v;
    if (!readRaw(v)) {
      Serial.println("ERR,TIMEOUT");
      return;
    }
    double d = v - mean;
    mean += d / i;
    m2 += d * (v - mean);
    if (v < vmin) vmin = v;
    if (v > vmax) vmax = v;
  }
  double sd = (n > 1) ? sqrt(m2 / (n - 1)) : 0.0;
  Serial.printf("DATA,%.2f,%.2f,%ld,%ld,%d\n", mean, sd, vmin, vmax, n);
}

void handleLine(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;
  String up = cmd;
  up.toUpperCase();

  if (up == "PING") {
    Serial.println("PONG");
  } else if (up.startsWith("R")) {
    int n = up.length() > 1 ? up.substring(1).toInt() : 20;
    cmdRead(n);
  } else if (up == "LIVE ON") {
    liveMode = true;
    Serial.println("OK");
  } else if (up == "LIVE OFF") {
    liveMode = false;
    Serial.println("OK");
  } else {
    Serial.println("ERR,UNKNOWN_CMD");
  }
}

void setup() {
  Serial.begin(BAUD);
  delay(500);
  hx.begin(PIN_DT, PIN_SCK);  // channel A, gain 128
  Serial.println("READY");
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      handleLine(lineBuf);
      lineBuf = "";
    } else if (lineBuf.length() < 64) {
      lineBuf += c;
    }
  }

  if (liveMode && hx.is_ready()) {
    Serial.printf("LIVE,%ld\n", hx.read());
  }
}
