#pragma once
// ===== ค่าตั้งค่าของเครื่อง (ปรับได้ที่ไฟล์นี้ที่เดียว) =====
// ค่าที่มี #ifndef สามารถตั้งทับได้จาก build_flags ใน platformio.ini

// ---------- จอ ----------
// TFT_DRIVER (ตั้งใน platformio.ini)
//   9342 = จอ 2.8" 320x240 ที่ใช้อยู่ (ILI9342 เป็นแนวนอนในตัว) — ตั้งค่าเดียวกับโปรเจกต์ farm / Cal-main
//   9488 = จอ 3.5" 480x320 (ILI9488)
// อย่าตั้ง 9488 กับจอ 2.8" เพราะไดรเวอร์ ILI9488 เป็นแนวตั้ง 320x480 ภาพจะตะแคง
#ifndef TFT_DRIVER
#  if defined(TFT_USE_ILI9488) && TFT_USE_ILI9488     // รองรับสวิตช์ชื่อเดิม
#    define TFT_DRIVER 9488
#  else
#    define TFT_DRIVER 9342
#  endif
#endif

#if TFT_DRIVER == 9488
#  define TFT_ROTATION       1          // แนวนอน 480x320 (ถ้าภาพกลับหัว ลอง 3)
#  define TFT_SPI_HZ         20000000   // ILI9488 ทาง SPI ไม่ควรเกิน ~27 MHz
#  define TFT_INVERT_DEFAULT 0
#else  // 9342
#  define TFT_ROTATION       0          // ILI9342 เป็นแนวนอนอยู่แล้ว ไม่ต้องหมุน (เหมือน farm)
#  define TFT_SPI_HZ         40000000
#  define TFT_INVERT_DEFAULT 0          // farm ไม่ได้กลับสี
// ทิศทางการวาดภาพ (คำสั่ง MADCTL 0x36) สั่งเองหลังเริ่มจอ เพราะ Arduino_GFX แต่ละเวอร์ชันตั้งไม่เหมือนกัน
//   0x40 = MX | RGB  ค่าเดียวกับ Arduino_GFX ที่ farm / Cal-main ใช้ (จาก GitHub)
//   ถ้ายังกลับซ้าย-ขวา ลอง 0x00 | กลับบน-ล่าง ลอง 0xC0 หรือ 0x80
//   ถ้าสีแดงกับน้ำเงินสลับกัน ให้บวก 0x08 (เช่น 0x48)
#  define TFT_MADCTL         0x40
#endif

// 1 = กลับสีจอ (ถ้าสีออกมากลับด้านเหมือนฟิล์มเนกาทีฟ ให้ลองสลับค่านี้)
#ifndef TFT_INVERT_COLORS
#define TFT_INVERT_COLORS TFT_INVERT_DEFAULT
#endif

// ค่า calibrate touch XPT2046 (จาก Arduino_GFX Example - TouchCalibration)
// ชุดนี้มาจาก touch.cpp ของโปรเจกต์ farm (จอ 2.8" rotation 0)
// ใช้กับจอ 3.5" ได้คร่าวๆ เพราะโค้ดย่อ/ขยายตามขนาดจอให้ แต่ควร calibrate ใหม่ถ้าแตะไม่ตรง
#define TOUCH_SWAP_XY  1
#define TOUCH_MAP_X1   3902
#define TOUCH_MAP_X2   185
#define TOUCH_MAP_Y1   218
#define TOUCH_MAP_Y2   3746

// 1 = พิมพ์พิกัดที่แตะออก Serial Monitor (ไว้เช็กว่า touch ทำงานและแตะตรงจุด)
#ifndef TOUCH_DEBUG
#define TOUCH_DEBUG 0
#endif

// ---------- เครื่องชั่ง ----------
// 1 = ไม่ต้องต่อ HX711 ใช้น้ำหนักจำลอง (ทดสอบหน้าจอได้ทุกหน้า)
#ifndef SCALE_SIMULATE
#define SCALE_SIMULATE 0
#endif

// ค่า calibration จาก results/calibration.json (cal 2026-11-14, 0-2000 g)
// สมการ: กรัม = (raw - CAL_OFFSET) / CAL_SCALE
// 2026-12-20 ประกอบลงบอร์ดจริง: raw ลดลงเมื่อแขวนของ (สายสัญญาณกลับด้าน) จึงใช้ CAL_SCALE ติดลบ
//   (เดิม 26.3661) ถ้าสลับสาย A+/A- ที่ HX711 แล้ว ให้เปลี่ยนกลับเป็นค่าบวก
//   CAL_OFFSET 8082.4 ตรงกับค่า raw ตอนไม่มีของ (วัดได้เฉลี่ย 8083)
#define CAL_SCALE   -26.3661f
#define CAL_OFFSET  8082.4f

#define SCALE_AVG_COUNT      10     // เฉลี่ย 10 ค่าล่าสุด (~1 วินาทีที่ 10 SPS)
#define SCALE_STABLE_SD_G    2.0f   // SD ของ 10 ค่าล่าสุดไม่เกินนี้ = "นิ่ง"
                                    // (บอร์ดจริง 2026-12-20: ไม่มีของ SD ต่อค่า ~1.3 g, เดิมตั้ง 0.5 g จะไม่ขึ้น STABLE เลย)
#define SCALE_NO_DATA_MS     2000   // ไม่ได้ค่าจาก HX711 นานเกินนี้ = เครื่องชั่งมีปัญหา
#define SCALE_DEBUG          1      // 1 = พิมพ์ "W,<กรัม>,<raw>,<stable>" ออก Serial ทุก 0.5 วินาที

// ---------- ขั้นตอนการทำงาน ----------
#define DONE_HOLD_MS        3000    // Value >= Input ค้างนานเท่านี้ -> จบรอบเอง (ส่ง success แล้วหลับ)
#define MAX_INPUT_G         5000    // ค่า input สูงสุดที่ยอมให้กรอก (g)
#define MIN_BAG_G           5.0f    // น้ำหนักบน load cell น้อยกว่านี้ = ยังไม่ได้แขวนถุง (กด START ไม่ได้)
// ทุกค่าบนจอและใน MQTT เป็นกรัม (g)

// ---------- Deep sleep (ปุ่มปลุกอยู่ที่ PIN_WAKE_BUTTON ใน pins.h) ----------
#define SETUP_IDLE_SLEEP_MS     180000  // หน้า Setup ไม่มีใครแตะจอ 3 นาที -> หลับ
#define SUCCESS_SEND_TIMEOUT_MS 20000   // รอส่ง "success" ได้นานสุด 20 วินาที (ไม่ทันจะส่งตอนตื่นรอบหน้า)
#define DONE_SHOW_MS            3000    // แสดงหน้า Done 3 วินาทีก่อนหลับ

// ---------- MQTT (WiFi / broker / user / pass อยู่ใน include/secrets.h) ----------
// topic = MQTT_TOPIC_PREFIX + serial_number เช่น "elex/48213907" (serial_number สุ่มครั้งแรกแล้วเก็บถาวรใน NVS)
#define MQTT_TOPIC_PREFIX   "elex/"
#define TELEMETRY_FAST_MS   1000    // ส่ง "progress" ทุก 1 วินาที ตอนหน้า Weighing
#define MQTT_RETRY_MS       5000    // ต่อ broker ไม่ได้ ลองใหม่ทุก 5 วินาที
#define NET_MSG_MAX         160     // ความยาว JSON สูงสุด
#define NET_QUEUE_LEN       8       // จำนวนข้อความที่รอส่งได้
#define NET_DEBUG           1       // 1 = พิมพ์ข้อความที่ส่งออก Serial Monitor

// ---------- โหมดจำลอง ----------
#define SIM_BAG_G           1000.0f // โหมดจำลอง: ถุงที่แขวนอยู่ตอนเปิดเครื่อง (Weight ที่จะอ่านได้)
#define SIM_FLOW_G_PER_S    25.0f   // ความเร็วน้ำไหลออกตอนจำลอง
