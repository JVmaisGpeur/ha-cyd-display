#pragma once

#include <ArduinoJson.h>
#include <lvgl.h>

typedef void (*ui_press_cb_t)(int page, int tile);
typedef void (*ui_page_cb_t)(int page);
/* A setting changed on the settings page: key "bl" (brightness %, final = finger lifted),
   "abl" (automatic brightness 0/1) or "slp" (sleep delay in minutes). */
typedef void (*ui_setting_cb_t)(const char *key, int value, bool final);

void ui_init(ui_press_cb_t on_press, ui_page_cb_t on_page);
void ui_set_setting_cb(ui_setting_cb_t on_setting);
/* Show the current values on the settings page (no callback is fired). */
void ui_settings_sync(int brightness, bool auto_brightness, int sleep_minutes, bool wake_on_hand);
/* Shown in the Information card of the settings page. */
void ui_set_info(const char *version, const char *ip);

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
