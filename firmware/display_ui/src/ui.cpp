/*
 * หน้าจอเครื่องชั่ง (LVGL 8.4) — 3 หน้า
 *
 * ตัวแปรที่ใช้ (หน่วยเป็นกรัม g ทั้งหมด)
 *   Input  = ปริมาณที่ต้องจ่ายออก (ผู้ใช้กรอก)
 *   Weight = น้ำหนักถุงจาก load cell ตอนกด START  -> ส่งเป็น "start_weight"
 *   Raw    = ค่าที่ชั่งได้จาก load cell          -> ส่งเป็น "current_weight"
 *   Value  = จ่ายออกไปแล้วเท่าไหร่ = Weight - Raw
 *
 *   1. SETUP    กรอก User ID และ Input, แขวนถุง (Weight อ่านจาก load cell สดๆ) -> ปุ่ม START
 *   2. RUNNING  แสดง Input, Value, Raw, % (= Value / Input), เวลา, ปุ่ม STOP (ถามยืนยันก่อน)
 *               ระหว่างนี้ส่ง status "progress" ขึ้น MQTT ทุก 1 วินาที (src/telemetry.cpp)
 *               -> ไปหน้า 3 เมื่อกด STOP หรือ Value >= Input ค้าง 3 วินาที
 *   3. DONE     ส่ง status "success" แล้วเครื่องเข้า deep sleep (src/main.cpp, src/power.cpp)
 *
 * ข้อความบนจอเป็นภาษาอังกฤษ เพราะฟอนต์ Montserrat ใน LVGL ไม่มีตัวอักษรไทย
 * หมายเหตุ: lv_label_set_text_fmt ไม่รองรับ %f (LV_SPRINTF_USE_FLOAT = 0) จึงใช้ snprintf แทน
 */
#include "ui.h"
#include "app_config.h"
#include "scale.h"
#include <lvgl.h>
#include <math.h>
#include <string.h>

// ---------- สี (palette: colorhunt.co/palette/f6e2e9fefaf3b8cfb384a282) ----------
// โทนเข้ม (19 พ.ย.): จอ TFT แสดงสีอ่อนจนดูซีด จึงเพิ่มความเข้มทุกสี  ค่าเดิมอยู่ท้ายบรรทัด
#define PAL_PINK   lv_color_hex(0xEDC3D1)    // เดิม 0xF6E2E9
#define PAL_CREAM  lv_color_hex(0xF3EBDD)    // เดิม 0xFEFAF3
#define PAL_SAGE   lv_color_hex(0x8FB389)    // เดิม 0xB8CFB3
#define PAL_GREEN  lv_color_hex(0x3F7A3B)    // เดิม 0x6E9E6B (palette จริง 0x84A282)

#define COL_BG     PAL_CREAM                 // พื้นหลังจอ
#define COL_TOPBAR lv_color_hex(0x2E5A2B)    // แถบด้านบน (เดิมใช้ PAL_GREEN)
#define COL_CARD   lv_color_hex(0xFFFFFF)    // กล่องค่าหลัก
#define COL_CARD2  PAL_PINK                  // กล่องข้อมูลรอง
#define COL_TEXT   lv_color_hex(0x16210F)    // ตัวหนังสือหลัก      เดิม 0x2F3A2E
#define COL_TEXT2  lv_color_hex(0x46553F)    // ตัวหนังสือรอง       เดิม 0x6F7F6B
#define COL_VALUE  lv_color_hex(0x285F24)    // ตัวเลขใหญ่          เดิม 0x5E7D5C
#define COL_BTN2   PAL_SAGE                  // ปุ่มรอง
// สีสถานะ
#define COL_GREEN  PAL_GREEN                 // ปกติ / พร้อม / START
#define COL_ORANGE lv_color_hex(0xC06A12)    // เตือน               เดิม 0xD99A4E
#define COL_RED    lv_color_hex(0xB0283F)    // หยุด / ผิดพลาด      เดิม 0xC96A7A
#define COL_GREY   lv_color_hex(0x8C9488)    // ปุ่มที่กดไม่ได้       เดิม 0xA9B2A6
#define COL_WIFI_OFF lv_color_hex(0x86A882)  // ไอคอน WiFi ตอนยังไม่ต่อ (จางบนแถบเขียวเข้ม)

// ---------- ขนาด (ปรับตามความละเอียดจอ 480x320 หรือ 320x240) ----------
static bool big_screen;
static lv_coord_t BAR_H, PAD, GAP, BTN_H;
static const lv_font_t *F_BIG, *F_MID, *F_NORM, *F_SMALL;

// ---------- สถานะ ----------
static UiScreen cur = UiScreen::SETUP;
static Session  s;
static bool     wifi_ok = false;
static uint32_t done_since = 0;    // เวลาที่ Value เริ่มถึง Input

#define N_SCREENS 3
static lv_obj_t *screens[N_SCREENS];
static lv_obj_t *top_wifi[N_SCREENS];
static char      sn_text[24] = "";    // "SN 12345678" (serial_number) แสดงบนแถบด้านบน

// หน้า 1
static lv_obj_t *lbl_setup_weight, *lbl_setup_stable;
static lv_obj_t *ta_user, *ta_input, *btn_start, *lbl_setup_msg, *kb;
// หน้า 2
static lv_obj_t *lbl_run_input, *lbl_run_raw, *lbl_run_time, *lbl_run_value, *lbl_run_hint, *bar_run, *lbl_run_pct;
static lv_obj_t *mbox_stop = NULL;
// หน้า 3
static lv_obj_t *lbl_done_value, *lbl_done_detail, *lbl_done_msg;

static void go(UiScreen next);

// =====================================================================
//  ตัวช่วยจัดรูปแบบข้อความ
// =====================================================================
// แสดงน้ำหนักเป็นกรัม ทศนิยม 1 ตำแหน่ง
static void fmt_g(char *b, size_t n, float g)
{
  if (fabsf(g) < 0.05f) g = 0;         // กัน "-0.0 g"
  snprintf(b, n, "%.1f g", g);
}

static void fmt_signed_g(char *b, size_t n, float g)
{
  if (fabsf(g) < 0.05f) g = 0;
  snprintf(b, n, "%+.1f g", g);
}

static void fmt_time(char *b, size_t n, uint32_t ms)
{
  uint32_t t = ms / 1000;
  if (t >= 3600) snprintf(b, n, "%lu:%02lu:%02lu", (unsigned long)(t / 3600), (unsigned long)(t / 60 % 60), (unsigned long)(t % 60));
  else           snprintf(b, n, "%02lu:%02lu", (unsigned long)(t / 60), (unsigned long)(t % 60));
}

// เปลี่ยนข้อความเฉพาะตอนที่ข้อความต่างจากเดิม (ไม่ให้ LVGL วาดซ้ำโดยไม่จำเป็น)
static void set_label(lv_obj_t *lbl, const char *txt)
{
  if (strcmp(lv_label_get_text(lbl), txt) != 0) lv_label_set_text(lbl, txt);
}

// =====================================================================
//  ตัวช่วยสร้าง widget
// =====================================================================
static lv_obj_t *make_label(lv_obj_t *parent, const char *txt, const lv_font_t *font, lv_color_t color)
{
  lv_obj_t *l = lv_label_create(parent);
  lv_label_set_text(l, txt);
  lv_obj_set_style_text_font(l, font, 0);
  lv_obj_set_style_text_color(l, color, 0);
  return l;
}

static lv_obj_t *make_button(lv_obj_t *parent, const char *txt, lv_color_t color, lv_event_cb_t cb)
{
  lv_obj_t *b = lv_btn_create(parent);
  lv_obj_set_height(b, BTN_H);
  lv_obj_set_style_bg_color(b, color, 0);
  lv_obj_set_style_bg_color(b, COL_GREY, LV_STATE_DISABLED);
  lv_obj_set_style_radius(b, 10, 0);
  lv_obj_add_event_cb(b, cb, LV_EVENT_CLICKED, NULL);
  // พื้นสว่าง -> ตัวหนังสือเข้ม, พื้นเข้ม -> ตัวหนังสือขาว
  lv_color_t tc = lv_color_brightness(color) > 170 ? COL_TEXT : lv_color_white();
  lv_obj_t *l = make_label(b, txt, F_NORM, tc);
  lv_obj_center(l);
  return b;
}

// กล่องพื้นขาวมุมมน เรียงของข้างในเป็นแนวตั้ง
static lv_obj_t *make_card(lv_obj_t *parent)
{
  lv_obj_t *c = lv_obj_create(parent);
  lv_obj_set_style_bg_color(c, COL_CARD, 0);
  lv_obj_set_style_border_width(c, 0, 0);
  lv_obj_set_style_radius(c, 10, 0);
  lv_obj_set_style_pad_all(c, big_screen ? 10 : 6, 0);
  lv_obj_set_style_pad_row(c, 2, 0);
  lv_obj_set_height(c, LV_SIZE_CONTENT);
  lv_obj_set_flex_flow(c, LV_FLEX_FLOW_COLUMN);
  lv_obj_clear_flag(c, LV_OBJ_FLAG_SCROLLABLE);
  return c;
}

// แถวแนวนอนโปร่งใส
static lv_obj_t *make_row(lv_obj_t *parent)
{
  lv_obj_t *r = lv_obj_create(parent);
  lv_obj_remove_style_all(r);
  lv_obj_set_size(r, LV_PCT(100), LV_SIZE_CONTENT);
  lv_obj_set_flex_flow(r, LV_FLEX_FLOW_ROW);
  lv_obj_set_flex_align(r, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
  lv_obj_set_style_pad_column(r, GAP, 0);
  lv_obj_clear_flag(r, LV_OBJ_FLAG_SCROLLABLE);
  return r;
}

// ช่องว่างที่ยืดเต็มพื้นที่ที่เหลือ (ดันปุ่มลงไปติดขอบล่าง)
static void make_spacer(lv_obj_t *parent)
{
  lv_obj_t *sp = lv_obj_create(parent);
  lv_obj_remove_style_all(sp);
  lv_obj_set_width(sp, LV_PCT(100));
  lv_obj_set_flex_grow(sp, 1);
}

// หน้าจอ + แถบด้านบน (ชื่อหน้า, ไอคอน WiFi) + พื้นที่เนื้อหา
static lv_obj_t *make_screen(UiScreen id, const char *title, lv_obj_t **body_out)
{
  int i = (int)id;
  lv_obj_t *scr = lv_obj_create(NULL);
  lv_obj_set_style_bg_color(scr, COL_BG, 0);
  lv_obj_clear_flag(scr, LV_OBJ_FLAG_SCROLLABLE);

  lv_obj_t *bar = lv_obj_create(scr);
  lv_obj_set_size(bar, LV_PCT(100), BAR_H);
  lv_obj_align(bar, LV_ALIGN_TOP_MID, 0, 0);
  lv_obj_set_style_bg_color(bar, COL_TOPBAR, 0);
  lv_obj_set_style_radius(bar, 0, 0);
  lv_obj_set_style_border_width(bar, 0, 0);
  lv_obj_set_style_pad_hor(bar, PAD, 0);
  lv_obj_set_style_pad_ver(bar, 0, 0);
  lv_obj_clear_flag(bar, LV_OBJ_FLAG_SCROLLABLE);

  lv_obj_t *t = make_label(bar, title, F_NORM, lv_color_white());
  lv_obj_align(t, LV_ALIGN_LEFT_MID, 0, 0);

  top_wifi[i] = make_label(bar, LV_SYMBOL_WIFI, F_NORM, COL_WIFI_OFF);   // เขียวเข้ม = ยังไม่ต่อ, ขาว = ต่อแล้ว
  lv_obj_align(top_wifi[i], LV_ALIGN_RIGHT_MID, 0, 0);

  lv_obj_t *sn_lbl = make_label(bar, sn_text, F_SMALL, lv_color_hex(0xE8F0E6));   // serial_number ของเครื่อง
  lv_obj_align(sn_lbl, LV_ALIGN_RIGHT_MID, big_screen ? -34 : -26, 0);


  lv_obj_t *body = lv_obj_create(scr);
  lv_obj_remove_style_all(body);
  lv_obj_set_size(body, LV_PCT(100), lv_disp_get_ver_res(NULL) - BAR_H);
  lv_obj_align(body, LV_ALIGN_BOTTOM_MID, 0, 0);
  lv_obj_set_flex_flow(body, LV_FLEX_FLOW_COLUMN);
  lv_obj_set_style_pad_all(body, PAD, 0);
  lv_obj_set_style_pad_row(body, GAP, 0);
  lv_obj_clear_flag(body, LV_OBJ_FLAG_SCROLLABLE);

  screens[i] = scr;
  *body_out = body;
  return scr;
}

// =====================================================================
//  หน้า 1: SETUP
// =====================================================================
// ช่องกรอกรับค่าเป็นกรัม
static float ta_value(lv_obj_t *ta) { return atof(lv_textarea_get_text(ta)); }

// เรียกทุก 100 ms ตอนอยู่หน้า Setup: อัปเดตน้ำหนักสด + เช็กว่ากด START ได้หรือยัง
static void setup_validate()
{
  float in = ta_value(ta_input);
  bool  has_user = lv_textarea_get_text(ta_user)[0] != '\0';
  bool  ok = scale_ok();
  bool  st = ok && scale_stable();
  float w  = ok ? scale_grams() : 0;

  char b[32];
  if (ok) {
    fmt_g(b, sizeof(b), w);
    set_label(lbl_setup_weight, b);
  } else {
    set_label(lbl_setup_weight, "--- g");
  }
  set_label(lbl_setup_stable, !ok ? "" : st ? "STABLE" : "settling...");
  lv_obj_set_style_text_color(lbl_setup_stable, st ? COL_GREEN : COL_ORANGE, 0);

  const char *msg = NULL;
  if (!ok)                              msg = "Load cell not responding";
  else if (!has_user)                   msg = "Enter User ID";
  else if (in <= 0)                     msg = "Enter Input";
  else if (in > MAX_INPUT_G)            msg = "Input is too large";
  else if (w < MIN_BAG_G)               msg = "Hang the bag on the load cell";
  else if (w < in)                      msg = "Bag is lighter than Input";
  else if (!st)                         msg = "Waiting for a stable weight...";

  if (msg) {
    lv_obj_add_state(btn_start, LV_STATE_DISABLED);
    set_label(lbl_setup_msg, msg);
    lv_obj_set_style_text_color(lbl_setup_msg, COL_ORANGE, 0);
  } else {
    lv_obj_clear_state(btn_start, LV_STATE_DISABLED);
    set_label(lbl_setup_msg, LV_SYMBOL_OK "  Ready - press START");
    lv_obj_set_style_text_color(lbl_setup_msg, COL_GREEN, 0);
  }
}

static void kb_hide()
{
  lv_obj_add_flag(kb, LV_OBJ_FLAG_HIDDEN);
  lv_keyboard_set_textarea(kb, NULL);
  lv_obj_clear_state(ta_user, LV_STATE_FOCUSED);
  lv_obj_clear_state(ta_input, LV_STATE_FOCUSED);
}

static void ta_event_cb(lv_event_t *e)
{
  lv_obj_t *ta = lv_event_get_target(e);
  lv_event_code_t code = lv_event_get_code(e);
  if (code == LV_EVENT_CLICKED) {             // แตะช่อง -> เปิดแป้นตัวเลข
    lv_keyboard_set_textarea(kb, ta);
    lv_obj_clear_flag(kb, LV_OBJ_FLAG_HIDDEN);
    lv_obj_move_foreground(kb);
  } else if (code == LV_EVENT_VALUE_CHANGED) {
    setup_validate();
  }
}

static void kb_event_cb(lv_event_t *e)
{
  lv_event_code_t code = lv_event_get_code(e);
  if (code == LV_EVENT_READY || code == LV_EVENT_CANCEL) {  // กด ✓ หรือ ⌨ บนแป้น
    kb_hide();
    setup_validate();
  }
}

static void start_cb(lv_event_t *e)
{
  (void)e;
  setup_validate();
  if (lv_obj_has_state(btn_start, LV_STATE_DISABLED)) return;

  s = Session();
  strlcpy(s.user_id, lv_textarea_get_text(ta_user), sizeof(s.user_id));
  s.input_g  = ta_value(ta_input);
  s.weight_g = scale_grams();            // Weight = น้ำหนักถุงจาก load cell ตอนกด START (ค่าเฉลี่ย, นิ่งแล้ว)
  s.raw_g    = s.weight_g;
  s.start_ms = millis();
  done_since = 0;
  kb_hide();

#if SCALE_SIMULATE
  scale_sim_goto(s.weight_g - s.input_g - 3, SIM_FLOW_G_PER_S); // น้ำค่อยๆ ไหลออกจนเกิน Input นิดหน่อย
#endif
  go(UiScreen::RUNNING);
}

static lv_obj_t *make_num_textarea(lv_obj_t *parent, const char *chars, uint32_t max_len, const char *placeholder)
{
  lv_obj_t *ta = lv_textarea_create(parent);
  lv_textarea_set_one_line(ta, true);
  lv_textarea_set_accepted_chars(ta, chars);
  lv_textarea_set_max_length(ta, max_len);
  lv_textarea_set_placeholder_text(ta, placeholder);
  lv_obj_set_style_text_font(ta, F_MID, 0);
  lv_obj_set_style_pad_ver(ta, big_screen ? 6 : 4, 0);   // เตี้ยลง ให้ 2 ช่องกรอกพอดีจอ 320x240
  lv_obj_set_flex_grow(ta, 1);
  lv_obj_add_event_cb(ta, ta_event_cb, LV_EVENT_ALL, NULL);
  return ta;
}

static void build_setup()
{
  lv_obj_t *body;
  lv_obj_t *scr = make_screen(UiScreen::SETUP, "1  Setup", &body);

  // User ID: ผู้ใช้ที่ชั่งรอบนี้ ต้องกรอกก่อนกด START
  lv_obj_t *row0 = make_row(body);
  lv_obj_t *l0 = make_label(row0, "User ID", F_NORM, COL_TEXT);
  lv_obj_set_width(l0, LV_PCT(32));
  ta_user = make_num_textarea(row0, "0123456789", USER_ID_MAX, "1-10 digits");

  lv_obj_t *row1 = make_row(body);
  lv_obj_t *l1 = make_label(row1, "Input (g)", F_NORM, COL_TEXT);
  lv_obj_set_width(l1, LV_PCT(32));
  ta_input = make_num_textarea(row1, "0123456789.", 7, "0");

  // Weight: อ่านจาก load cell สดๆ (ไม่ต้องกรอก) ใช้ค่าตอนกด START
  lv_obj_t *row2 = make_row(body);
  lv_obj_t *l2 = make_label(row2, "Weight (g)", F_NORM, COL_TEXT);
  lv_obj_set_width(l2, LV_PCT(32));
  lbl_setup_weight = make_label(row2, "--- g", F_MID, COL_VALUE);
  lv_obj_set_flex_grow(lbl_setup_weight, 1);
  lbl_setup_stable = make_label(row2, "", F_SMALL, COL_ORANGE);

  lbl_setup_msg = make_label(body, "", F_NORM, COL_ORANGE);

  make_spacer(body);
  btn_start = make_button(body, LV_SYMBOL_PLAY "   START", COL_GREEN, start_cb);
  lv_obj_set_width(btn_start, LV_PCT(100));

  // แป้นตัวเลข (ซ่อนไว้ แตะช่องกรอกแล้วค่อยแสดง)
  kb = lv_keyboard_create(scr);
  lv_keyboard_set_mode(kb, LV_KEYBOARD_MODE_NUMBER);
  lv_obj_set_size(kb, LV_PCT(100), LV_PCT(45));
  lv_obj_align(kb, LV_ALIGN_BOTTOM_MID, 0, 0);
  lv_obj_set_style_text_font(kb, F_NORM, 0);
  lv_obj_add_event_cb(kb, kb_event_cb, LV_EVENT_ALL, NULL);
  lv_obj_add_flag(kb, LV_OBJ_FLAG_HIDDEN);
}

// =====================================================================
//  หน้า 2: RUNNING
// =====================================================================
static void finish_running(bool auto_stop)
{
  if (mbox_stop) {
    lv_msgbox_close(mbox_stop);
    mbox_stop = NULL;
  }
  s.end_ms = millis();
  s.auto_stopped = auto_stop;
  if (scale_ok()) {                      // ค่าสุดท้ายที่จะส่งไปกับ "success"
    s.raw_g = scale_grams();
    s.value_g = s.weight_g - s.raw_g;
  }
  go(UiScreen::DONE);                    // main.cpp จะส่ง success แล้วพาเครื่องเข้า deep sleep
}

static void stop_mbox_cb(lv_event_t *e)
{
  lv_obj_t *m = lv_event_get_current_target(e);
  const char *t = lv_msgbox_get_active_btn_text(m);
  bool stop = t && strcmp(t, "Stop") == 0;
  mbox_stop = NULL;
  lv_msgbox_close_async(m);      // ปิดแบบ async เพราะอยู่ใน event ของกล่องนี้เอง
  if (stop) finish_running(false);
}

static void stop_cb(lv_event_t *e)
{
  (void)e;
  if (mbox_stop) return;
  static const char *btns[] = {"Stop", "Cancel", ""};
  mbox_stop = lv_msgbox_create(NULL, "Stop weighing?", "Send the result and go to sleep.", btns, false);
  lv_obj_set_width(mbox_stop, LV_PCT(70));
  lv_obj_center(mbox_stop);
  lv_obj_add_event_cb(mbox_stop, stop_mbox_cb, LV_EVENT_VALUE_CHANGED, NULL);
}

static void build_running()
{
  lv_obj_t *body;
  make_screen(UiScreen::RUNNING, "2  Weighing", &body);

  lv_obj_t *scr = screens[(int)UiScreen::RUNNING];

  // แถวบน: INPUT | ELAPSED
  lv_obj_t *row = make_row(body);
  lv_obj_t *c_in = make_card(row);
  lv_obj_set_style_bg_color(c_in, COL_CARD2, 0);
  lv_obj_set_flex_grow(c_in, 1);
  make_label(c_in, "INPUT", F_SMALL, COL_TEXT2);
  lbl_run_input = make_label(c_in, "0.0 g", F_MID, COL_TEXT);

  lv_obj_t *c_time = make_card(row);
  lv_obj_set_style_bg_color(c_time, COL_CARD2, 0);
  lv_obj_set_flex_grow(c_time, 1);
  make_label(c_time, "ELAPSED", F_SMALL, COL_TEXT2);
  lbl_run_time = make_label(c_time, "00:00", F_MID, COL_TEXT);

  // แถวกลาง: VALUE (ใหญ่) | RAW (น้ำหนักทั้งหมดบนเครื่องชั่ง = ถุง + น้ำ) วางข้างกัน
  lv_obj_t *vrow = make_row(body);
  lv_obj_set_flex_align(vrow, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
  lv_obj_t *c_val = make_card(vrow);
  lv_obj_set_flex_grow(c_val, 2);
  lv_obj_set_flex_align(c_val, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
  make_label(c_val, "VALUE  (weight - raw)", F_SMALL, COL_TEXT2);
  lbl_run_value = make_label(c_val, "0.0 g", F_BIG, COL_VALUE);
  lbl_run_hint = make_label(c_val, "", F_SMALL, COL_TEXT2);

  lv_obj_t *c_raw = make_card(vrow);
  lv_obj_set_flex_grow(c_raw, 1);
  lv_obj_set_flex_align(c_raw, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
  make_label(c_raw, "RAW", F_SMALL, COL_TEXT2);
  lbl_run_raw = make_label(c_raw, "0.0 g", big_screen ? F_MID : F_NORM, COL_TEXT);
  make_label(c_raw, "load cell", F_SMALL, COL_TEXT2);

  lv_obj_t *prow = make_row(body);
  bar_run = lv_bar_create(prow);
  lv_bar_set_range(bar_run, 0, 100);
  lv_obj_set_height(bar_run, big_screen ? 16 : 12);
  lv_obj_set_style_bg_color(bar_run, PAL_PINK, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(bar_run, LV_OPA_COVER, LV_PART_MAIN);
  lv_obj_set_style_bg_color(bar_run, PAL_GREEN, LV_PART_INDICATOR);
  lv_obj_set_flex_grow(bar_run, 1);
  lbl_run_pct = make_label(prow, "0%", F_NORM, COL_TEXT);
  lv_obj_set_width(lbl_run_pct, big_screen ? 56 : 44);
  lv_obj_set_style_text_align(lbl_run_pct, LV_TEXT_ALIGN_RIGHT, 0);

  make_spacer(body);
  lv_obj_t *b = make_button(body, LV_SYMBOL_STOP "   STOP", COL_RED, stop_cb);
  lv_obj_set_width(b, LV_PCT(100));

  // ให้กล่อง RAW สูงเท่ากล่อง VALUE
  lv_obj_update_layout(scr);
  lv_obj_set_height(c_raw, lv_obj_get_height(c_val));
}

static void update_running()
{
  char b[48];
  uint32_t now = millis();

  fmt_g(b, sizeof(b), s.input_g);
  set_label(lbl_run_input, b);
  fmt_time(b, sizeof(b), now - s.start_ms);
  set_label(lbl_run_time, b);

  if (!scale_ok()) {
    set_label(lbl_run_raw, "--- g");
    set_label(lbl_run_value, "--- g");
    lv_obj_set_style_text_color(lbl_run_value, COL_RED, 0);
    set_label(lbl_run_hint, "Load cell not responding");
    done_since = 0;
    return;
  }

  float raw_g = scale_grams();           // Raw = ค่าที่ชั่งได้จาก load cell
  s.raw_g = raw_g;                       // ส่งเป็น current_weight
  fmt_g(b, sizeof(b), raw_g);
  set_label(lbl_run_raw, b);

  float value = s.weight_g - raw_g;      // Value = จ่ายออกไปแล้ว = Weight - Raw
  s.value_g = value;                     // เก็บไว้ส่ง MQTT (ค่าสุดท้ายจะค้างอยู่หลังหยุด)
  fmt_g(b, sizeof(b), value);
  set_label(lbl_run_value, b);

  int pct = 0;
  if (s.input_g > 0) pct = (int)lroundf(value / s.input_g * 100.0f);
  pct = constrain(pct, 0, 100);
  lv_bar_set_value(bar_run, pct, LV_ANIM_OFF);
  snprintf(b, sizeof(b), "%d%%", pct);
  set_label(lbl_run_pct, b);

  // จ่ายครบ: Value >= Input ค้าง 3 วินาที -> จบรอบเอง
  if (value >= s.input_g) {
    if (done_since == 0) done_since = now;
    uint32_t held = now - done_since;
    lv_obj_set_style_text_color(lbl_run_value, COL_GREEN, 0);
    if (held >= DONE_HOLD_MS) {
      finish_running(true);
      return;
    }
    snprintf(b, sizeof(b), "Input reached - finishing in %lu s", (unsigned long)((DONE_HOLD_MS - held + 999) / 1000));
    set_label(lbl_run_hint, b);
  } else {
    done_since = 0;
    lv_obj_set_style_text_color(lbl_run_value, COL_VALUE, 0);
    set_label(lbl_run_hint, "Auto finish when Value = Input");
  }
}

// =====================================================================
//  หน้า 3: DONE (ส่ง success แล้วหลับ — main.cpp เป็นคนสั่ง)
// =====================================================================
static void build_done()
{
  lv_obj_t *body;
  make_screen(UiScreen::DONE, "3  Done", &body);

  lv_obj_t *c = make_card(body);
  lv_obj_set_width(c, LV_PCT(100));
  lv_obj_set_flex_align(c, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
  make_label(c, LV_SYMBOL_OK "  DISPENSED", F_SMALL, COL_TEXT2);
  lbl_done_value  = make_label(c, "0.0 g", F_BIG, COL_GREEN);
  lbl_done_detail = make_label(c, "", F_SMALL, COL_TEXT2);
  lv_obj_set_width(lbl_done_detail, LV_PCT(100));          // ขึ้นบรรทัดใหม่ถ้ายาวเกินจอ
  lv_obj_set_style_text_align(lbl_done_detail, LV_TEXT_ALIGN_CENTER, 0);

  make_spacer(body);
  lbl_done_msg = make_label(body, "", F_NORM, COL_TEXT);
  lv_obj_set_width(lbl_done_msg, LV_PCT(100));
  lv_obj_set_style_text_align(lbl_done_msg, LV_TEXT_ALIGN_CENTER, 0);
  make_spacer(body);
}

static void show_done()
{
  char b[96], v[24], in[24], t[16];
  fmt_g(v, sizeof(v), s.value_g);
  set_label(lbl_done_value, v);
  fmt_g(in, sizeof(in), s.input_g);
  fmt_time(t, sizeof(t), s.end_ms - s.start_ms);
  snprintf(b, sizeof(b), "User %s  |  Input %s  |  Time %s  |  %s", s.user_id, in, t, s.auto_stopped ? "auto" : "STOP");
  set_label(lbl_done_detail, b);
  set_label(lbl_done_msg, "Sending result...");
}

void ui_set_done_message(const char *msg)
{
  set_label(lbl_done_msg, msg);
}

// =====================================================================
//  ส่วนกลาง
// =====================================================================
static void go(UiScreen next)
{
  cur = next;
  if (next == UiScreen::DONE)   show_done();
  if (next == UiScreen::SETUP)  setup_validate();
  lv_scr_load_anim(screens[(int)next], LV_SCR_LOAD_ANIM_FADE_ON, 150, 0, false);
  ui_update();
}

void ui_init(uint32_t serial_number)
{
  snprintf(sn_text, sizeof(sn_text), "SN %08lu", (unsigned long)serial_number);

  lv_coord_t w = lv_disp_get_hor_res(NULL);
  big_screen = (w >= 480);
  BAR_H   = big_screen ? 40 : 30;
  PAD     = big_screen ? 12 : 6;
  GAP     = big_screen ? 8 : 5;
  BTN_H   = big_screen ? 52 : 40;
  F_BIG   = big_screen ? &lv_font_montserrat_48 : &lv_font_montserrat_32;
  F_MID   = big_screen ? &lv_font_montserrat_24 : &lv_font_montserrat_20;
  F_NORM  = big_screen ? &lv_font_montserrat_18 : &lv_font_montserrat_14;
  F_SMALL = big_screen ? &lv_font_montserrat_14 : &lv_font_montserrat_10;

  // ธีม LVGL ใช้สีจาก palette (แป้นตัวเลข, ช่องกรอก, กล่องยืนยัน)
  lv_disp_t *disp = lv_disp_get_default();
  lv_theme_t *th = lv_theme_default_init(disp, PAL_GREEN, PAL_SAGE, false, F_NORM);
  lv_disp_set_theme(disp, th);

  build_setup();
  build_running();
  build_done();

  cur = UiScreen::SETUP;
  lv_scr_load(screens[0]);
  setup_validate();
}

void ui_update()
{
  switch (cur) {
    case UiScreen::SETUP:        setup_validate(); break;
    case UiScreen::RUNNING:      update_running(); break;
    case UiScreen::DONE:         break;
  }
}

void ui_set_wifi(bool connected)
{
  wifi_ok = connected;
  for (int i = 0; i < N_SCREENS; i++)
    lv_obj_set_style_text_color(top_wifi[i], connected ? lv_color_white() : COL_WIFI_OFF, 0);
}

UiScreen ui_screen() { return cur; }
const Session &ui_session() { return s; }
