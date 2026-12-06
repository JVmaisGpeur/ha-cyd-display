// Host simulator: runs the real firmware UI (ui.cpp + LVGL 8.3) on a PC.
// Reads protocol messages (one JSON per line) on stdin, like the screen does.
// Extra commands: {"t":"snap","file":"x.ppm"}  {"t":"click","x":..,"y":..}  {"t":"wait","ms":..}  {"t":"drag","x":..,"y":..,"dy":..}
#include <stdio.h>
#include <string>
#include <iostream>
#include <chrono>
#include "Arduino.h"
#include "ui.h"

static uint16_t fb[240][320];
static uint32_t g_ms = 0;
extern "C" uint32_t millis(void) { return g_ms; }

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
extern "C" int mbedtls_base64_decode(unsigned char *dst, size_t dlen, size_t *olen, const unsigned char *src, size_t slen) {
  size_t o = 0; uint32_t acc = 0; int bits = 0;
  for (size_t i = 0; i < slen; i++) {
    if (src[i] == '=') break;
    const char *p = strchr(B64, src[i]); if (!p || !src[i]) return -1;
    acc = (acc << 6) | (uint32_t)(p - B64); bits += 6;
    if (bits >= 8) { bits -= 8; if (o >= dlen) return -0x2A; dst[o++] = (acc >> bits) & 0xff; }
  }
  *olen = o; return 0;
}

static void flush_cb(lv_disp_drv_t *d, const lv_area_t *a, lv_color_t *px) {
  for (int y = a->y1; y <= a->y2; y++)
    for (int x = a->x1; x <= a->x2; x++) fb[y][x] = (px++)->full;
  lv_disp_flush_ready(d);
}

static int touch_x = 0, touch_y = 0; static bool touch_down = false;
static void touch_cb(lv_indev_drv_t *, lv_indev_data_t *data) {
  data->point.x = touch_x; data->point.y = touch_y;
  data->state = touch_down ? LV_INDEV_STATE_PR : LV_INDEV_STATE_REL;
}

static void pump(int ms) { for (int i = 0; i < ms; i += 5) { g_ms += 5; lv_timer_handler(); } }

static void on_press(int p, int t) { printf("{\"t\":\"press\",\"p\":%d,\"i\":%d}\n", p, t); fflush(stdout); }
static void on_page(int p) { printf("{\"t\":\"page\",\"p\":%d}\n", p); fflush(stdout); }

static void on_setting(const char *k, int v, bool final) {
  if (final) { printf("{\"t\":\"set\",\"%s\":%d}\n", k, v); fflush(stdout); }
}

static void snap(const char *file) {
  pump(100);
  FILE *f = fopen(file, "wb");
  fprintf(f, "P6\n320 240\n255\n");
  for (int y = 0; y < 240; y++) for (int x = 0; x < 320; x++) {
    uint16_t c = fb[y][x];
    unsigned char rgb[3] = {(unsigned char)(((c >> 11) & 0x1f) * 255 / 31), (unsigned char)(((c >> 5) & 0x3f) * 255 / 63), (unsigned char)((c & 0x1f) * 255 / 31)};
    fwrite(rgb, 1, 3, f);
  }
  fclose(f);
}

int main() {
  lv_init();
  static lv_disp_draw_buf_t buf; static lv_color_t b1[320 * 24];
  lv_disp_draw_buf_init(&buf, b1, nullptr, 320 * 24);
  static lv_disp_drv_t dd; lv_disp_drv_init(&dd);
  dd.hor_res = 320; dd.ver_res = 240; dd.flush_cb = flush_cb; dd.draw_buf = &buf;
  lv_disp_drv_register(&dd);
  static lv_indev_drv_t id; lv_indev_drv_init(&id);
  id.type = LV_INDEV_TYPE_POINTER; id.read_cb = touch_cb; lv_indev_drv_register(&id);
  ui_init(on_press, on_page);
  ui_set_setting_cb(on_setting);
  ui_set_info("1.2.0", "192.0.2.10");
  pump(50);
  std::string line;
  while (std::getline(std::cin, line)) {
    if (line.empty()) continue;
    JsonDocument doc;
    if (deserializeJson(doc, line)) { fprintf(stderr, "bad json\n"); return 2; }
    const char *t = doc["t"] | "";
    if (!strcmp(t, "icon")) { if (!icons_put(doc["k"] | "", doc["s"] | 0, doc["d"] | "")) { fprintf(stderr, "icon rejected %s\n", (const char*)(doc["k"] | "")); return 3; } }
    else if (!strcmp(t, "layout")) ui_build(doc);
    else if (!strcmp(t, "upd")) ui_update(doc);
    else if (!strcmp(t, "hdr")) ui_set_header(doc["r"] | "");
    else if (!strcmp(t, "page")) ui_show_page(doc["p"] | 0);
    else if (!strcmp(t, "cfg")) ui_settings_sync(doc["bl"] | 80, doc["abl"] | false, doc["slp"] | 0, doc["hnd"] | false);
    else if (!strcmp(t, "msg")) ui_show_message(doc["a"] | "", doc["b"] | "", doc["c"] | "");
    else if (!strcmp(t, "snap")) snap(doc["file"] | "snap.ppm");
    else if (!strcmp(t, "wait")) pump(doc["ms"] | 100);
    else if (!strcmp(t, "drag")) { /* finger moved by dy pixels, then lifted */
      touch_x = doc["x"]; touch_y = doc["y"]; int dy = doc["dy"] | 0; touch_down = true; pump(60);
      for (int i = 1; i <= 12; i++) { touch_y = (int)doc["y"] + dy * i / 12; pump(20); }
      touch_down = false; pump(600);
    }
    else if (!strcmp(t, "click")) {
      touch_x = doc["x"]; touch_y = doc["y"]; touch_down = true; pump(100); touch_down = false; pump(100);
    }
    pump(20);
  }
  printf("{\"t\":\"done\",\"pages\":%d,\"current\":%d}\n", ui_page_count(), ui_current_page());
  return 0;
}
