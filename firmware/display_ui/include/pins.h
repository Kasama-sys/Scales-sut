#pragma once
// ===== ขาที่ต่อทั้งหมด (ESP32 Dev Module) =====

// จอ ILI9341 (SPI)
#define PIN_TFT_CS    15
#define PIN_TFT_DC    2
#define PIN_TFT_RST   4
#define PIN_TFT_BL    32    // ไฟจอ (ถ้าต่อขา LED เข้า 3V3 ตรงๆ ขานี้ไม่มีผลอะไร)

// SPI ที่จอกับ touch ใช้ร่วมกัน
#define PIN_SPI_SCK   18
#define PIN_SPI_MOSI  23
#define PIN_SPI_MISO  19

// Touch XPT2046
#define PIN_TOUCH_CS  27

// HX711 เครื่องชั่ง (ใช้ใน src/scale.cpp)
#define PIN_HX711_DT  26    // ย้ายจาก 27 เพราะชนกับ PIN_TOUCH_CS
#define PIN_HX711_SCK 14

// ปุ่มปลุกจาก deep sleep: ต่อระหว่างขานี้กับ GND (ต้องเป็นขา RTC: 0,2,4,12-15,25-27,32-39)
#define PIN_WAKE_BUTTON 33
