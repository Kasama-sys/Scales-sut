#pragma once
#include <Arduino.h>

extern int16_t touch_last_x;
extern int16_t touch_last_y;

void touch_init(int16_t w, int16_t h, uint8_t r);
bool touch_has_signal();
bool touch_touched();
bool touch_released();
