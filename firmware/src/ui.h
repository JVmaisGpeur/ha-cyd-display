#pragma once

#include <ArduinoJson.h>
#include <lvgl.h>

typedef void (*ui_press_cb_t)(int page, int tile);
typedef void (*ui_page_cb_t)(int page);

void ui_init(ui_press_cb_t on_press, ui_page_cb_t on_page);

/* Full-screen message (Wi-Fi setup, waiting for Home Assistant...). */
void ui_show_message(const char *title, const char *line1, const char *line2);
void ui_hide_message();
bool ui_message_visible();

/* Layout and live values sent by the Home Assistant integration. */
void ui_build(JsonDocument &doc);
void ui_update(JsonDocument &doc);
void ui_set_header(const char *text);
void ui_show_page(int page);
int ui_current_page();
int ui_page_count();

/* Icons are rendered by Home Assistant as 8-bit alpha masks (size x size). */
bool icons_put(const char *key, int size, const char *b64);
