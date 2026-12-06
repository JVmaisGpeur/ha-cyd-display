#include "ui.h"

#include <Arduino.h>

#include <map>
#include <string>
#include <vector>

#include "mbedtls/base64.h"

LV_FONT_DECLARE(roboto_12);
LV_FONT_DECLARE(roboto_14);
LV_FONT_DECLARE(roboto_22);

/* Colours of the Home Assistant dark theme */
#define C_BG 0x111111
#define C_CARD 0x1c1c1c
#define C_CARD_PRESSED 0x2c2c2c
#define C_OFF 0x2a2a2a
#define C_TEXT 0xe1e1e1
#define C_TEXT2 0x9b9b9b
#define C_ACCENT 0x03a9f4
#define C_NAV_OFF 0x777777
#define C_ARC_BG 0x333333

#define SCREEN_W 320
#define SCREEN_H 240
#define HEADER_H 24
#define NAV_H 34
#define CONTENT_H (SCREEN_H - HEADER_H - NAV_H)
#define MAX_PAGES 8
#define TILES_PER_PAGE 4
#define ENERGY_CARDS 3

enum PageType { PAGE_ENERGY, PAGE_TILES, PAGE_SETTINGS };

/* Energy page, "flow" style: nodes linked to the home, dots moving with the power. */
enum FlowNode { FN_SOLAR, FN_GRID, FN_BATTERY, FN_HOME, FN_COUNT };
#define FLOW_LINKS 3 /* solar, grid and battery, each linked to the home */
#define FLOW_DOTS 2

struct FlowLink {
  lv_point_t pts[2];          /* source edge -> home edge */
  lv_obj_t *line = nullptr;
  lv_obj_t *dot[FLOW_DOTS] = {nullptr, nullptr};
  int dir = 0;                /* +1 towards the home, -1 away from it, 0 idle */
  uint32_t dur = 0;
};

struct FlowView {
  FlowLink link[FLOW_LINKS];
  lv_obj_t *node[FN_COUNT] = {};
  lv_obj_t *value[FN_COUNT] = {};
  lv_obj_t *bat_arc = nullptr;
  lv_obj_t *bat_sub = nullptr;
};

struct TileUi {
  lv_obj_t *card = nullptr;
  lv_obj_t *circle = nullptr;
  lv_obj_t *img = nullptr;
  lv_obj_t *name = nullptr;
  lv_obj_t *state = nullptr;
  lv_color_t color;
};

struct PageUi {
  PageType type = PAGE_TILES;
  lv_obj_t *cont = nullptr;
  std::string title;
  /* energy */
  lv_obj_t *arc = nullptr;
  lv_obj_t *gauge_value = nullptr;
  lv_obj_t *gauge_sub = nullptr;
  lv_obj_t *card_value[ENERGY_CARDS] = {nullptr, nullptr, nullptr};
  FlowView *flow = nullptr; /* heap: animations keep a pointer to it */
  /* tiles */
  TileUi tiles[TILES_PER_PAGE];
  /* settings */
  lv_obj_t *bl_slider = nullptr;
  lv_obj_t *bl_value = nullptr;
  lv_obj_t *abl_switch = nullptr;
  lv_obj_t *hnd_switch = nullptr;
  lv_obj_t *slp_value = nullptr;
  lv_obj_t *info_chev = nullptr;
  lv_obj_t *info_ver = nullptr;
  lv_obj_t *info_ip = nullptr;
};

struct Icon {
  lv_img_dsc_t dsc;
  uint8_t *data;
};

static std::map<std::string, Icon *> g_icons;
static std::vector<PageUi> g_pages;
static std::vector<lv_obj_t *> g_nav_imgs;
static int g_current = 0;

static lv_obj_t *g_scr, *g_hdr_title, *g_hdr_right, *g_content, *g_nav;
static lv_obj_t *g_msg, *g_msg_title, *g_msg_l1, *g_msg_l2;
static ui_press_cb_t g_on_press = nullptr;
static ui_page_cb_t g_on_page = nullptr;
static ui_setting_cb_t g_on_setting = nullptr;

/* Settings page state */
static std::vector<int> g_sleep_steps;
static std::string g_never = "-";
static int g_bl = 80, g_slp = 0;
static bool g_abl = false, g_hnd = false;
static std::string g_info_version = "-", g_info_ip = "-";
#define INFO_H_CLOSED 46
#define INFO_H_OPEN 104

/* ---------- helpers ---------- */

static lv_obj_t *make_box(lv_obj_t *parent, int x, int y, int w, int h, uint32_t bg, int radius) {
  lv_obj_t *o = lv_obj_create(parent);
  lv_obj_remove_style_all(o);
  lv_obj_set_pos(o, x, y);
  lv_obj_set_size(o, w, h);
  lv_obj_set_style_bg_color(o, lv_color_hex(bg), 0);
  lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
  lv_obj_set_style_radius(o, radius, 0);
  lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_clear_flag(o, LV_OBJ_FLAG_CLICKABLE);
  return o;
}

static lv_obj_t *make_label(lv_obj_t *parent, const lv_font_t *font, uint32_t color, const char *text) {
  lv_obj_t *l = lv_label_create(parent);
  lv_obj_set_style_text_font(l, font, 0);
  lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
  lv_label_set_text(l, text ? text : "");
  return l;
}

static lv_color_t parse_color(const char *s, uint32_t fallback) {
  if (!s || s[0] != '#' || strlen(s) < 7) return lv_color_hex(fallback);
  return lv_color_hex(strtoul(s + 1, nullptr, 16));
}

/* Icon background: the entity colour faded into the card colour (like HA tiles). */
static lv_color_t faded(lv_color_t c) { return lv_color_mix(c, lv_color_hex(C_CARD), 64); }

static const lv_img_dsc_t *icon_get(const char *key) {
  if (!key || !*key) return nullptr;
  auto it = g_icons.find(key);
  return it == g_icons.end() ? nullptr : &it->second->dsc;
}

static lv_obj_t *make_icon(lv_obj_t *parent, const char *key, lv_color_t color) {
  lv_obj_t *img = lv_img_create(parent);
  const lv_img_dsc_t *d = icon_get(key);
  if (d) lv_img_set_src(img, d);
  lv_obj_set_style_img_recolor(img, color, 0);
  lv_obj_set_style_img_recolor_opa(img, LV_OPA_COVER, 0);
  lv_obj_center(img);
  return img;
}

bool icons_put(const char *key, int size, const char *b64) {
  if (!key || !b64 || size <= 0 || size > 64) return false;
  size_t need = (size_t)size * size;
  size_t olen = 0;
  uint8_t *buf = (uint8_t *)malloc(need);
  if (!buf) return false;
  if (mbedtls_base64_decode(buf, need, &olen, (const unsigned char *)b64, strlen(b64)) != 0 || olen != need) {
    free(buf);
    return false;
  }
  Icon *ic;
  auto it = g_icons.find(key);
  if (it != g_icons.end()) {
    ic = it->second;
    lv_img_cache_invalidate_src(&ic->dsc);
    free(ic->data);
  } else {
    ic = new Icon();
    g_icons[key] = ic;
  }
  ic->data = buf;
  memset(&ic->dsc, 0, sizeof(ic->dsc));
  ic->dsc.header.cf = LV_IMG_CF_ALPHA_8BIT;
  ic->dsc.header.always_zero = 0;
  ic->dsc.header.w = size;
  ic->dsc.header.h = size;
  ic->dsc.data_size = need;
  ic->dsc.data = buf;
  return true;
}

/* ---------- events ---------- */

static void tile_clicked(lv_event_t *e) {
  intptr_t code = (intptr_t)lv_event_get_user_data(e);
  if (g_on_press) g_on_press((int)(code >> 8), (int)(code & 0xff));
}

static void nav_clicked(lv_event_t *e) {
  int page = (int)(intptr_t)lv_event_get_user_data(e);
  ui_show_page(page);
  if (g_on_page) g_on_page(page);
}

static void gesture_cb(lv_event_t *e) {
  if (g_pages.size() < 2 || ui_message_visible()) return;
  lv_dir_t dir = lv_indev_get_gesture_dir(lv_indev_get_act());
  int n = (int)g_pages.size();
  int next = g_current;
  if (dir == LV_DIR_LEFT) next = (g_current + 1) % n;
  else if (dir == LV_DIR_RIGHT) next = (g_current + n - 1) % n;
  else return;
  ui_show_page(next);
  if (g_on_page) g_on_page(next);
}

/* ---------- init / messages ---------- */

void ui_init(ui_press_cb_t on_press, ui_page_cb_t on_page) {
  g_on_press = on_press;
  g_on_page = on_page;

  g_scr = lv_scr_act();
  lv_obj_set_style_bg_color(g_scr, lv_color_hex(C_BG), 0);
  lv_obj_set_style_bg_opa(g_scr, LV_OPA_COVER, 0);
  lv_obj_clear_flag(g_scr, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_add_event_cb(g_scr, gesture_cb, LV_EVENT_GESTURE, nullptr);

  g_hdr_title = make_label(g_scr, &roboto_12, C_TEXT2, "");
  lv_obj_set_pos(g_hdr_title, 10, 5);
  g_hdr_right = make_label(g_scr, &roboto_12, C_TEXT2, "");
  lv_label_set_recolor(g_hdr_right, true); /* "#2196f3 ●#" draws a coloured dot (Tempo) */
  lv_obj_align(g_hdr_right, LV_ALIGN_TOP_RIGHT, -10, 5);

  g_content = make_box(g_scr, 0, HEADER_H, SCREEN_W, CONTENT_H, C_BG, 0);
  g_nav = make_box(g_scr, 0, SCREEN_H - NAV_H, SCREEN_W, NAV_H, C_CARD, 0);

  g_msg = make_box(g_scr, 0, 0, SCREEN_W, SCREEN_H, C_BG, 0);
  g_msg_title = make_label(g_msg, &roboto_22, C_TEXT, "");
  lv_obj_align(g_msg_title, LV_ALIGN_TOP_MID, 0, 40);
  g_msg_l1 = make_label(g_msg, &roboto_14, C_TEXT, "");
  g_msg_l2 = make_label(g_msg, &roboto_12, C_TEXT2, "");
  lv_obj_t *lines[] = {g_msg_l1, g_msg_l2};
  for (lv_obj_t *l : lines) {
    lv_obj_set_width(l, SCREEN_W - 30);
    lv_label_set_long_mode(l, LV_LABEL_LONG_WRAP);
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
  }
  lv_obj_align(g_msg_l1, LV_ALIGN_TOP_MID, 0, 90);
  lv_obj_align(g_msg_l2, LV_ALIGN_TOP_MID, 0, 160);
}

void ui_show_message(const char *title, const char *line1, const char *line2) {
  lv_label_set_text(g_msg_title, title ? title : "");
  lv_label_set_text(g_msg_l1, line1 ? line1 : "");
  lv_label_set_text(g_msg_l2, line2 ? line2 : "");
  lv_obj_clear_flag(g_msg, LV_OBJ_FLAG_HIDDEN);
  lv_obj_move_foreground(g_msg);
}

void ui_hide_message() { lv_obj_add_flag(g_msg, LV_OBJ_FLAG_HIDDEN); }

bool ui_message_visible() { return !lv_obj_has_flag(g_msg, LV_OBJ_FLAG_HIDDEN); }

void ui_set_header(const char *text) { lv_label_set_text(g_hdr_right, text ? text : ""); }

/* ---------- page builders ---------- */

static void build_energy(PageUi &pu, JsonObject p) {
  pu.type = PAGE_ENERGY;
  lv_color_t green = lv_color_hex(0x4caf50);

  /* Battery gauge card */
  lv_obj_t *card = make_box(pu.cont, 8, 4, 130, 172, C_CARD, 12);
  lv_obj_t *arc = lv_arc_create(card);
  lv_obj_remove_style_all(arc);
  lv_obj_set_size(arc, 104, 104);
  lv_obj_align(arc, LV_ALIGN_TOP_MID, 0, 10);
  lv_arc_set_bg_angles(arc, 135, 45);
  lv_arc_set_range(arc, 0, 100);
  lv_arc_set_value(arc, 0);
  lv_obj_clear_flag(arc, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_arc_width(arc, 10, LV_PART_MAIN);
  lv_obj_set_style_arc_color(arc, lv_color_hex(C_ARC_BG), LV_PART_MAIN);
  lv_obj_set_style_arc_rounded(arc, true, LV_PART_MAIN);
  lv_obj_set_style_arc_width(arc, 10, LV_PART_INDICATOR);
  lv_obj_set_style_arc_color(arc, green, LV_PART_INDICATOR);
  lv_obj_set_style_arc_rounded(arc, true, LV_PART_INDICATOR);
  pu.arc = arc;

  pu.gauge_value = make_label(arc, &roboto_22, C_TEXT, "—");
  lv_obj_center(pu.gauge_value);

  lv_obj_t *lbl = make_label(card, &roboto_12, C_TEXT2, p["gauge_label"] | "");
  lv_obj_align(lbl, LV_ALIGN_TOP_MID, 0, 118);
  pu.gauge_sub = make_label(card, &roboto_14, C_TEXT, "");
  lv_obj_align(pu.gauge_sub, LV_ALIGN_TOP_MID, 0, 138);

  /* Solar / home / grid cards */
  JsonArray cards = p["cards"].as<JsonArray>();
  for (int i = 0; i < ENERGY_CARDS; i++) {
    JsonObject c = cards[i];
    const char *label = c["label"] | "";
    lv_obj_t *box = make_box(pu.cont, 146, 4 + i * 60, 166, 52, C_CARD, 12);
    if (!*label) lv_obj_add_flag(box, LV_OBJ_FLAG_HIDDEN);
    lv_color_t col = parse_color(c["color"] | "", C_ACCENT);
    lv_obj_t *circle = make_box(box, 10, 11, 30, 30, 0, 15);
    lv_obj_set_style_bg_color(circle, faded(col), 0);
    make_icon(circle, c["icon"] | "", col);
    lv_obj_t *l = make_label(box, &roboto_12, C_TEXT2, label);
    lv_obj_set_pos(l, 50, 7);
    pu.card_value[i] = make_label(box, &roboto_14, C_TEXT, "—");
    lv_obj_set_pos(pu.card_value[i], 50, 25);
  }
}

/* Node centres and radius in the content area (320 x 182). */
static const int FLOW_X[FN_COUNT] = {150, 42, 150, 266};
static const int FLOW_Y[FN_COUNT] = {34, 91, 148, 91};
static const int FLOW_R[FN_COUNT] = {27, 27, 27, 33};

static void flow_anim_cb(void *var, int32_t v) {
  FlowLink *l = (FlowLink *)var;
  for (int d = 0; d < FLOW_DOTS; d++) {
    int32_t t = (v + d * 1000 / FLOW_DOTS) % 1000;
    if (l->dir < 0) t = 1000 - t;
    int x = l->pts[0].x + (l->pts[1].x - l->pts[0].x) * t / 1000;
    int y = l->pts[0].y + (l->pts[1].y - l->pts[0].y) * t / 1000;
    lv_obj_set_pos(l->dot[d], x - 3, y - 3);
  }
}

static void flow_set(FlowLink &l, int dir, float watts) {
  uint32_t dur = 0;
  if (dir) {
    float w = fabsf(watts);
    dur = (uint32_t)constrain(4000.0f / (1.0f + w / 500.0f), 700.0f, 4000.0f);
  }
  bool same_speed = l.dur && dur && (l.dur > dur ? l.dur - dur : dur - l.dur) * 100 < l.dur * 15;
  if (dir == l.dir && (dir == 0 || same_speed)) return;
  lv_anim_del(&l, nullptr);
  l.dir = dir;
  l.dur = dur;
  for (int d = 0; d < FLOW_DOTS; d++) {
    if (dir) lv_obj_clear_flag(l.dot[d], LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(l.dot[d], LV_OBJ_FLAG_HIDDEN);
  }
  if (!dir) return;
  lv_anim_t a;
  lv_anim_init(&a);
  lv_anim_set_var(&a, &l);
  lv_anim_set_exec_cb(&a, flow_anim_cb);
  lv_anim_set_values(&a, 0, 999);
  lv_anim_set_time(&a, dur);
  lv_anim_set_repeat_count(&a, LV_ANIM_REPEAT_INFINITE);
  lv_anim_start(&a);
}

static void flow_free(PageUi &pu) {
  if (!pu.flow) return;
  for (FlowLink &l : pu.flow->link) lv_anim_del(&l, nullptr);
  delete pu.flow;
  pu.flow = nullptr;
}

static void build_flow(PageUi &pu, JsonObject p) {
  pu.type = PAGE_ENERGY;
  FlowView *f = new FlowView();
  pu.flow = f;
  JsonArray cards = p["cards"].as<JsonArray>();
  /* cards: solar, home, grid (same order as the "cards" style) */
  JsonObject c_of[FN_COUNT] = {cards[0], cards[2], JsonObject(), cards[1]};
  bool battery = p["battery"] | false;
  const char *labels[FN_COUNT] = {c_of[0]["label"] | "", c_of[1]["label"] | "",
                                  battery ? (p["gauge_label"] | "") : "", c_of[3]["label"] | ""};
  lv_color_t cols[FN_COUNT] = {parse_color(c_of[0]["color"] | "", 0xffc107), parse_color(c_of[1]["color"] | "", 0x9e9e9e),
                               lv_color_hex(0x4caf50), parse_color(c_of[3]["color"] | "", C_ACCENT)};

  /* Links first, so that the nodes are drawn over their ends */
  const FlowNode src[FLOW_LINKS] = {FN_SOLAR, FN_GRID, FN_BATTERY};
  for (int i = 0; i < FLOW_LINKS; i++) {
    FlowLink &l = f->link[i];
    int n = src[i];
    float dx = FLOW_X[FN_HOME] - FLOW_X[n], dy = FLOW_Y[FN_HOME] - FLOW_Y[n];
    float len = sqrtf(dx * dx + dy * dy);
    l.pts[0].x = FLOW_X[n] + dx * FLOW_R[n] / len;
    l.pts[0].y = FLOW_Y[n] + dy * FLOW_R[n] / len;
    l.pts[1].x = FLOW_X[FN_HOME] - dx * FLOW_R[FN_HOME] / len;
    l.pts[1].y = FLOW_Y[FN_HOME] - dy * FLOW_R[FN_HOME] / len;
    l.line = lv_line_create(pu.cont);
    lv_line_set_points(l.line, l.pts, 2);
    lv_obj_clear_flag(l.line, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_line_width(l.line, 2, 0);
    lv_obj_set_style_line_color(l.line, lv_color_mix(cols[n], lv_color_hex(C_BG), 110), 0);
    lv_obj_set_style_line_rounded(l.line, true, 0);
    for (int d = 0; d < FLOW_DOTS; d++) {
      l.dot[d] = make_box(pu.cont, l.pts[0].x - 3, l.pts[0].y - 3, 7, 7, 0, LV_RADIUS_CIRCLE);
      lv_obj_set_style_bg_color(l.dot[d], cols[n], 0);
      lv_obj_add_flag(l.dot[d], LV_OBJ_FLAG_HIDDEN);
    }
    if (!*labels[n] || !*labels[FN_HOME]) {
      lv_obj_add_flag(l.line, LV_OBJ_FLAG_HIDDEN);
      l.dir = 2; /* never animated */
    }
  }

  for (int n = 0; n < FN_COUNT; n++) {
    int r = FLOW_R[n];
    lv_obj_t *node = make_box(pu.cont, FLOW_X[n] - r, FLOW_Y[n] - r, 2 * r, 2 * r, C_CARD, LV_RADIUS_CIRCLE);
    lv_obj_set_style_border_color(node, cols[n], 0);
    lv_obj_set_style_border_width(node, n == FN_HOME ? 3 : 2, 0);
    f->node[n] = node;
    if (n == FN_BATTERY) {
      lv_obj_set_style_border_width(node, 0, 0);
      lv_obj_t *arc = lv_arc_create(node);
      lv_obj_remove_style_all(arc);
      lv_obj_set_size(arc, 2 * r, 2 * r);
      lv_obj_center(arc);
      lv_arc_set_bg_angles(arc, 0, 360);
      lv_arc_set_rotation(arc, 270);
      lv_arc_set_range(arc, 0, 100);
      lv_arc_set_value(arc, 0);
      lv_obj_clear_flag(arc, LV_OBJ_FLAG_CLICKABLE);
      lv_obj_set_style_arc_width(arc, 3, LV_PART_MAIN);
      lv_obj_set_style_arc_color(arc, lv_color_hex(C_ARC_BG), LV_PART_MAIN);
      lv_obj_set_style_arc_width(arc, 3, LV_PART_INDICATOR);
      lv_obj_set_style_arc_color(arc, cols[n], LV_PART_INDICATOR);
      f->bat_arc = arc;
      f->value[n] = make_label(node, &roboto_14, C_TEXT, "—");
      lv_obj_align(f->value[n], LV_ALIGN_CENTER, 0, -7);
      f->bat_sub = make_label(node, &roboto_12, C_TEXT2, "");
      lv_obj_align(f->bat_sub, LV_ALIGN_CENTER, 0, 10);
    } else {
      lv_obj_t *img = make_icon(node, c_of[n]["icon"] | "", cols[n]);
      lv_obj_align(img, LV_ALIGN_CENTER, 0, -8);
      f->value[n] = make_label(node, &roboto_12, C_TEXT, "—");
      lv_obj_align(f->value[n], LV_ALIGN_CENTER, 0, 11);
    }
    /* Name next to the node: left of solar and battery, under grid and home */
    lv_obj_t *name = make_label(pu.cont, &roboto_12, C_TEXT2, labels[n]);
    if (n == FN_SOLAR || n == FN_BATTERY) {
      lv_obj_align_to(name, node, LV_ALIGN_OUT_LEFT_MID, -8, 0);
    } else {
      lv_obj_align_to(name, node, LV_ALIGN_OUT_BOTTOM_MID, 0, 2);
    }
    if (!*labels[n]) {
      lv_obj_add_flag(node, LV_OBJ_FLAG_HIDDEN);
      lv_obj_add_flag(name, LV_OBJ_FLAG_HIDDEN);
    }
  }
}

static void update_flow(FlowView *f, JsonDocument &doc) {
  JsonArray cards = doc["cards"].as<JsonArray>();
  const FlowNode card_node[ENERGY_CARDS] = {FN_SOLAR, FN_HOME, FN_GRID};
  for (int i = 0; i < ENERGY_CARDS && i < (int)cards.size(); i++) {
    lv_label_set_text(f->value[card_node[i]], cards[i] | "—");
  }
  JsonObject g = doc["gauge"];
  if (!g.isNull()) {
    lv_color_t col = parse_color(g["color"] | "", 0x4caf50);
    int pct = g["pct"] | 0;
    lv_arc_set_value(f->bat_arc, constrain(pct, 0, 100));
    lv_obj_set_style_arc_color(f->bat_arc, col, LV_PART_INDICATOR);
    lv_label_set_text(f->value[FN_BATTERY], g["text"] | "—");
    /* The dots show the direction: drop the "+ " / "− " sign so the value fits in the circle */
    const char *sub = g["sub"] | "";
    if (!strncmp(sub, "+ ", 2)) sub += 2;
    else if (!strncmp(sub, "â ", 4)) sub += 4; /* U+2212 minus */
    lv_label_set_text(f->bat_sub, sub);
    lv_obj_set_style_text_color(f->bat_sub, col, 0);
  }
  JsonObject w = doc["flow"];
  if (w.isNull()) return;
  /* s: solar >= 0; g: grid, + = import; b: battery, + = charging */
  float sw = w["s"] | 0.0f, gw = w["g"] | 0.0f, bw = w["b"] | 0.0f;
  const float idle = 10.0f;
  float watts[FLOW_LINKS] = {sw, gw, bw};
  int dirs[FLOW_LINKS] = {sw > idle ? 1 : 0, gw > idle ? 1 : (gw < -idle ? -1 : 0), bw < -idle ? 1 : (bw > idle ? -1 : 0)};
  for (int i = 0; i < FLOW_LINKS; i++) {
    if (f->link[i].dir == 2) continue; /* hidden link */
    flow_set(f->link[i], dirs[i], watts[i]);
  }
}

static void build_tiles(PageUi &pu, JsonObject p, int page_index) {
  pu.type = PAGE_TILES;
  JsonArray tiles = p["tiles"].as<JsonArray>();
  for (int i = 0; i < TILES_PER_PAGE; i++) {
    JsonObject t = tiles[i];
    TileUi &tu = pu.tiles[i];
    const char *name = t["name"] | "";
    int x = 8 + (i % 2) * 156;
    int y = 4 + (i / 2) * 90;
    tu.color = parse_color(t["color"] | "", C_ACCENT);
    tu.card = make_box(pu.cont, x, y, 148, 82, C_CARD, 12);
    if (t.isNull() || !*name) {
      lv_obj_add_flag(tu.card, LV_OBJ_FLAG_HIDDEN);
      continue;
    }
    lv_obj_add_flag(tu.card, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_bg_color(tu.card, lv_color_hex(C_CARD_PRESSED), LV_STATE_PRESSED);
    lv_obj_add_event_cb(tu.card, tile_clicked, LV_EVENT_CLICKED, (void *)(intptr_t)((page_index << 8) | i));

    tu.circle = make_box(tu.card, 10, 24, 34, 34, C_OFF, 17);
    tu.img = make_icon(tu.circle, t["icon"] | "", lv_color_hex(C_TEXT2));

    tu.name = make_label(tu.card, &roboto_14, C_TEXT, name);
    lv_obj_set_size(tu.name, 88, roboto_14.line_height);  // one line, "…" if too long
    lv_label_set_long_mode(tu.name, LV_LABEL_LONG_DOT);
    lv_obj_set_pos(tu.name, 52, 22);

    tu.state = make_label(tu.card, &roboto_12, C_TEXT2, "");
    lv_obj_set_size(tu.state, 88, roboto_12.line_height);
    lv_label_set_long_mode(tu.state, LV_LABEL_LONG_DOT);
    lv_obj_set_pos(tu.state, 52, 43);
  }
}

/* ---------- settings page ---------- */

static void sleep_text(char *buf, size_t n, int minutes) {
  if (minutes <= 0) snprintf(buf, n, "%s", g_never.c_str());
  else if (minutes >= 60 && minutes % 60 == 0) snprintf(buf, n, "%d h", minutes / 60);
  else snprintf(buf, n, "%d min", minutes);
}

static void settings_refresh() {
  char buf[24];
  for (PageUi &pu : g_pages) {
    if (pu.type != PAGE_SETTINGS) continue;
    lv_slider_set_value(pu.bl_slider, g_bl, LV_ANIM_OFF);
    snprintf(buf, sizeof(buf), "%d %%", g_bl);
    lv_label_set_text(pu.bl_value, buf);
    if (g_abl) lv_obj_add_state(pu.abl_switch, LV_STATE_CHECKED);
    else lv_obj_clear_state(pu.abl_switch, LV_STATE_CHECKED);
    if (g_hnd) lv_obj_add_state(pu.hnd_switch, LV_STATE_CHECKED);
    else lv_obj_clear_state(pu.hnd_switch, LV_STATE_CHECKED);
    sleep_text(buf, sizeof(buf), g_slp);
    lv_label_set_text(pu.slp_value, buf);
  }
}

void ui_settings_sync(int brightness, bool auto_brightness, int sleep_minutes, bool wake_on_hand) {
  g_bl = brightness;
  g_abl = auto_brightness;
  g_hnd = wake_on_hand;
  g_slp = sleep_minutes;
  settings_refresh();
}

void ui_set_setting_cb(ui_setting_cb_t on_setting) { g_on_setting = on_setting; }

static void slider_cb(lv_event_t *e) {
  lv_obj_t *s = lv_event_get_target(e);
  g_bl = lv_slider_get_value(s);
  bool final = lv_event_get_code(e) == LV_EVENT_RELEASED;
  settings_refresh();
  if (g_on_setting) g_on_setting("bl", g_bl, final);
}

/* user data: "abl" (automatic brightness) or "hnd" (wake on approach) */
static void switch_cb(lv_event_t *e) {
  const char *key = (const char *)lv_event_get_user_data(e);
  bool on = lv_obj_has_state(lv_event_get_target(e), LV_STATE_CHECKED);
  if (!strcmp(key, "hnd")) g_hnd = on;
  else g_abl = on;
  settings_refresh();
  if (g_on_setting) g_on_setting(key, on ? 1 : 0, true);
}

static lv_obj_t *make_switch_card(lv_obj_t *parent, int y, const char *label, const char *key) {
  lv_obj_t *c = make_box(parent, 8, y, 304, 46, C_CARD, 12);
  lv_obj_t *l = make_label(c, &roboto_14, C_TEXT, label);
  lv_obj_align(l, LV_ALIGN_LEFT_MID, 14, 0);
  lv_obj_t *sw = lv_switch_create(c);
  lv_obj_set_size(sw, 46, 24);
  lv_obj_align(sw, LV_ALIGN_RIGHT_MID, -14, 0);
  lv_obj_set_style_bg_color(sw, lv_color_hex(C_ARC_BG), LV_PART_MAIN);
  lv_obj_set_style_bg_color(sw, lv_color_hex(C_ACCENT), LV_PART_INDICATOR | LV_STATE_CHECKED);
  lv_obj_set_ext_click_area(sw, 10);
  lv_obj_clear_flag(sw, LV_OBJ_FLAG_GESTURE_BUBBLE);
  lv_obj_add_event_cb(sw, switch_cb, LV_EVENT_VALUE_CHANGED, (void *)key);
  return sw;
}

static void sleep_step_cb(lv_event_t *e) {
  int dir = (int)(intptr_t)lv_event_get_user_data(e);
  if (g_sleep_steps.empty()) return;
  int idx = 0; /* nearest step at or below the current delay */
  for (size_t i = 0; i < g_sleep_steps.size(); i++)
    if (g_sleep_steps[i] <= g_slp) idx = (int)i;
  idx = constrain(idx + dir, 0, (int)g_sleep_steps.size() - 1);
  g_slp = g_sleep_steps[idx];
  settings_refresh();
  if (g_on_setting) g_on_setting("slp", g_slp, true);
}

static lv_obj_t *make_step_button(lv_obj_t *parent, int x, const char *text, int dir) {
  lv_obj_t *b = make_box(parent, x, 8, 40, 40, C_OFF, 20);
  lv_obj_add_flag(b, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_bg_color(b, lv_color_hex(C_CARD_PRESSED), LV_STATE_PRESSED);
  lv_obj_add_event_cb(b, sleep_step_cb, LV_EVENT_CLICKED, (void *)(intptr_t)dir);
  lv_obj_t *l = make_label(b, &roboto_22, C_TEXT, text);
  lv_obj_center(l);
  return b;
}

static void info_refresh() {
  for (PageUi &pu : g_pages) {
    if (pu.type != PAGE_SETTINGS || !pu.info_ver) continue;
    lv_label_set_text(pu.info_ver, g_info_version.c_str());
    lv_label_set_text(pu.info_ip, g_info_ip.c_str());
  }
}

void ui_set_info(const char *version, const char *ip) {
  g_info_version = version && *version ? version : "-";
  g_info_ip = ip && *ip ? ip : "-";
  info_refresh();
}

/* Information card: a tap opens or closes it (drop-down) */
static void info_clicked(lv_event_t *e) {
  lv_obj_t *card = lv_event_get_target(e);
  lv_obj_t *chev = (lv_obj_t *)lv_event_get_user_data(e);
  bool open = lv_obj_get_height(card) < INFO_H_OPEN;
  lv_obj_set_height(card, open ? INFO_H_OPEN : INFO_H_CLOSED);
  lv_label_set_text(chev, open ? LV_SYMBOL_UP : LV_SYMBOL_DOWN);
  lv_obj_update_layout(card);
  if (open) lv_obj_scroll_to_view(card, LV_ANIM_ON);
}

static lv_obj_t *info_row(lv_obj_t *card, int y, const char *name) {
  lv_obj_t *l = make_label(card, &roboto_14, C_TEXT2, name);
  lv_obj_set_pos(l, 14, y);
  lv_obj_t *v = make_label(card, &roboto_14, C_TEXT, "-");
  lv_obj_align(v, LV_ALIGN_TOP_RIGHT, -14, y);
  return v;
}

static void build_settings(PageUi &pu, JsonObject p) {
  pu.type = PAGE_SETTINGS;
  JsonObject labels = p["labels"];
  g_never = (const char *)(labels["never"] | "-");
  g_sleep_steps.clear();
  for (JsonVariant v : p["steps"].as<JsonArray>()) g_sleep_steps.push_back(v.as<int>());
  if (g_sleep_steps.empty()) g_sleep_steps.push_back(0);
  lv_color_t accent = lv_color_hex(C_ACCENT);

  /* Brightness */
  lv_obj_t *c1 = make_box(pu.cont, 8, 4, 304, 62, C_CARD, 12);
  lv_obj_t *l1 = make_label(c1, &roboto_14, C_TEXT, labels["bl"] | "");
  lv_obj_set_pos(l1, 14, 8);
  pu.bl_value = make_label(c1, &roboto_14, C_TEXT2, "");
  lv_obj_align(pu.bl_value, LV_ALIGN_TOP_RIGHT, -14, 8);
  lv_obj_t *s = lv_slider_create(c1);
  lv_obj_set_size(s, 256, 8);
  lv_obj_set_pos(s, 24, 40);
  lv_slider_set_range(s, 5, 100);
  lv_obj_set_style_bg_color(s, lv_color_hex(C_ARC_BG), LV_PART_MAIN);
  lv_obj_set_style_bg_color(s, accent, LV_PART_INDICATOR);
  lv_obj_set_style_bg_color(s, accent, LV_PART_KNOB);
  lv_obj_set_style_pad_all(s, 6, LV_PART_KNOB);
  lv_obj_set_ext_click_area(s, 14);
  lv_obj_clear_flag(s, LV_OBJ_FLAG_GESTURE_BUBBLE); /* dragging must not change page */
  lv_obj_add_event_cb(s, slider_cb, LV_EVENT_VALUE_CHANGED, nullptr);
  lv_obj_add_event_cb(s, slider_cb, LV_EVENT_RELEASED, nullptr);
  pu.bl_slider = s;

  /* Automatic brightness */
  pu.abl_switch = make_switch_card(pu.cont, 72, labels["abl"] | "", "abl");

  /* Sleep delay: − value + */
  lv_obj_t *c3 = make_box(pu.cont, 8, 124, 304, 56, C_CARD, 12);
  lv_obj_t *l3 = make_label(c3, &roboto_14, C_TEXT, labels["slp"] | "");
  lv_obj_align(l3, LV_ALIGN_LEFT_MID, 14, 0);
  make_step_button(c3, 150, "\xE2\x88\x92", -1); /* − */
  pu.slp_value = make_label(c3, &roboto_14, C_TEXT, "");
  lv_obj_set_width(pu.slp_value, 64);
  lv_obj_set_style_text_align(pu.slp_value, LV_TEXT_ALIGN_CENTER, 0);
  lv_obj_set_pos(pu.slp_value, 192, 19);
  make_step_button(c3, 256, "+", 1);

  /* Wake when a hand comes near the light sensor (below the screen: scroll) */
  pu.hnd_switch = make_switch_card(pu.cont, 186, labels["hnd"] | "", "hnd");

  /* Information (drop-down): firmware version and IP address */
  lv_obj_t *c4 = make_box(pu.cont, 8, 238, 304, INFO_H_CLOSED, C_CARD, 12);
  lv_obj_add_flag(c4, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_bg_color(c4, lv_color_hex(C_CARD_PRESSED), LV_STATE_PRESSED);
  lv_obj_set_style_clip_corner(c4, true, 0);
  lv_obj_t *l4 = make_label(c4, &roboto_14, C_TEXT, labels["info"] | "");
  lv_obj_set_pos(l4, 14, 14);
  pu.info_chev = make_label(c4, &lv_font_montserrat_14, C_TEXT2, LV_SYMBOL_DOWN);
  lv_obj_align(pu.info_chev, LV_ALIGN_TOP_RIGHT, -14, 15);
  pu.info_ver = info_row(c4, 48, labels["version"] | "Version");
  pu.info_ip = info_row(c4, 74, labels["ip"] | "IP");
  lv_obj_add_event_cb(c4, info_clicked, LV_EVENT_CLICKED, pu.info_chev);

  /* The page scrolls vertically to reach the cards below the screen */
  lv_obj_add_flag(pu.cont, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_flag(pu.cont, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_scroll_dir(pu.cont, LV_DIR_VER);
  lv_obj_set_scrollbar_mode(pu.cont, LV_SCROLLBAR_MODE_ACTIVE);
  lv_obj_set_style_pad_bottom(pu.cont, 8, 0);
}

void ui_build(JsonDocument &doc) {
  for (PageUi &pu : g_pages) flow_free(pu);
  lv_obj_clean(g_content);
  lv_obj_clean(g_nav);
  g_pages.clear();
  g_nav_imgs.clear();

  JsonArray pages = doc["pages"].as<JsonArray>();
  int n = 0;
  for (JsonObject p : pages) {
    if (n >= MAX_PAGES) break;
    PageUi pu;
    pu.title = p["title"] | "";
    pu.cont = make_box(g_content, 0, 0, SCREEN_W, CONTENT_H, C_BG, 0);
    lv_obj_add_flag(pu.cont, LV_OBJ_FLAG_HIDDEN);
    const char *type = p["type"] | "tiles";
    if (strcmp(type, "energy") == 0) {
      if (strcmp(p["style"] | "cards", "flow") == 0) build_flow(pu, p);
      else build_energy(pu, p);
    }
    else if (strcmp(type, "settings") == 0) build_settings(pu, p);
    else build_tiles(pu, p, n);
    g_pages.push_back(pu);
    n++;
  }
  settings_refresh();
  info_refresh();

  int idx = 0;
  for (JsonObject p : pages) {
    if (idx >= n) break;
    int w = SCREEN_W / n;
    lv_obj_t *btn = make_box(g_nav, idx * w, 0, w, NAV_H, C_CARD, 0);
    lv_obj_add_flag(btn, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_bg_color(btn, lv_color_hex(C_CARD_PRESSED), LV_STATE_PRESSED);
    lv_obj_add_event_cb(btn, nav_clicked, LV_EVENT_CLICKED, (void *)(intptr_t)idx);
    g_nav_imgs.push_back(make_icon(btn, p["nav"] | "", lv_color_hex(C_NAV_OFF)));
    idx++;
  }

  if (n == 0) {
    lv_label_set_text(g_hdr_title, "");
    ui_show_message(doc["empty_title"] | "", doc["empty_text"] | "", "");
    return;
  }
  ui_hide_message();
  int start = doc["start"] | 0;
  if (start < 0 || start >= n) start = 0;
  ui_show_page(start);
}

void ui_show_page(int page) {
  if (page < 0 || page >= (int)g_pages.size()) return;
  for (size_t i = 0; i < g_pages.size(); i++) {
    if ((int)i == page) lv_obj_clear_flag(g_pages[i].cont, LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(g_pages[i].cont, LV_OBJ_FLAG_HIDDEN);
  }
  for (size_t i = 0; i < g_nav_imgs.size(); i++) {
    lv_obj_set_style_img_recolor(g_nav_imgs[i], lv_color_hex((int)i == page ? C_ACCENT : C_NAV_OFF), 0);
  }
  lv_label_set_text(g_hdr_title, g_pages[page].title.c_str());
  g_current = page;
}

int ui_current_page() { return g_current; }
int ui_page_count() { return (int)g_pages.size(); }

/* ---------- live updates ---------- */

void ui_update(JsonDocument &doc) {
  int p = doc["p"] | -1;
  if (p < 0 || p >= (int)g_pages.size()) return;
  PageUi &pu = g_pages[p];
  if (pu.type == PAGE_SETTINGS) return;

  if (pu.type == PAGE_ENERGY && pu.flow) {
    update_flow(pu.flow, doc);
    return;
  }
  if (pu.type == PAGE_ENERGY) {
    JsonObject g = doc["gauge"];
    if (!g.isNull()) {
      int pct = g["pct"] | 0;
      lv_arc_set_value(pu.arc, constrain(pct, 0, 100));
      lv_color_t col = parse_color(g["color"] | "", 0x4caf50);
      lv_obj_set_style_arc_color(pu.arc, col, LV_PART_INDICATOR);
      lv_label_set_text(pu.gauge_value, g["text"] | "—");
      lv_label_set_text(pu.gauge_sub, g["sub"] | "");
      lv_obj_set_style_text_color(pu.gauge_sub, col, 0);
    }
    JsonArray cards = doc["cards"].as<JsonArray>();
    for (int i = 0; i < ENERGY_CARDS && i < (int)cards.size(); i++) {
      lv_label_set_text(pu.card_value[i], cards[i] | "—");
    }
    return;
  }

  for (JsonObject t : doc["tiles"].as<JsonArray>()) {
    int i = t["i"] | -1;
    if (i < 0 || i >= TILES_PER_PAGE) continue;
    TileUi &tu = pu.tiles[i];
    if (!tu.img) continue;
    const char *color = t["color"];
    if (color) tu.color = parse_color(color, C_ACCENT);
    const char *key = t["k"];
    if (key) {
      const lv_img_dsc_t *d = icon_get(key);
      if (d && lv_img_get_src(tu.img) != d) lv_img_set_src(tu.img, d);
    }
    bool on = t["on"] | false;
    lv_obj_set_style_bg_color(tu.circle, on ? faded(tu.color) : lv_color_hex(C_OFF), 0);
    lv_obj_set_style_img_recolor(tu.img, on ? tu.color : lv_color_hex(C_TEXT2), 0);
    const char *state = t["state"];
    if (state) lv_label_set_text(tu.state, state);
  }
}
