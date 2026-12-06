/*
 * CYD Display - firmware for the ESP32-2432S028 ("Cheap Yellow Display").
 *
 * The screen holds no Home Assistant configuration: the "CYD Display"
 * integration sends the layout, the icons and the live values over a
 * WebSocket (port 81) and receives the touch events.
 *
 * MIT License - JVmaisGpeur
 */
#include <Arduino.h>
#include <ArduinoJson.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <SPI.h>
#include <TFT_eSPI.h>
#include <Update.h>
#include <WebServer.h>
#include <WebSocketsServer.h>
#include <WiFi.h>
#include <WiFiManager.h>
#include <XPT2046_Touchscreen.h>
#include <lvgl.h>

#include "ui.h"

#ifndef CYD_ENV
#define CYD_ENV "cyd"
#endif
#ifndef FW_VERSION
#define FW_VERSION "dev"
#endif
#ifndef CYD_MODEL
#define CYD_MODEL "ESP32-2432S028"
#endif
#ifndef CYD_DEFAULT_INVERT
#define CYD_DEFAULT_INVERT 0
#endif

/* ---------- board pins ---------- */
#define PIN_BACKLIGHT 21
#define PIN_LDR 34
#define PIN_LED_R 4
#define PIN_LED_G 16
#define PIN_LED_B 17
#define PIN_BOOT 0

#define TOUCH_CS 33
#define TOUCH_IRQ 36
#define TOUCH_MOSI 32
#define TOUCH_MISO 39
#define TOUCH_CLK 25

/* Raw touch range of the XPT2046 on this board (landscape). */
#define TOUCH_X_MIN 200
#define TOUCH_X_MAX 3700
#define TOUCH_Y_MIN 240
#define TOUCH_Y_MAX 3800

#define CH_BACKLIGHT 0
#define CH_LED_R 1
#define CH_LED_G 2
#define CH_LED_B 3

#define WS_PORT 81

/* ---------- globals ---------- */
static TFT_eSPI tft;
static SPIClass touchSpi(VSPI);
static XPT2046_Touchscreen ts(TOUCH_CS, TOUCH_IRQ);
static WebSocketsServer ws(WS_PORT);
static WebServer http(80);
static Preferences prefs;

static lv_disp_draw_buf_t drawBuf;
static lv_color_t buf1[320 * 24];

static String deviceId;
static String lang = "fr";

struct Settings {
  uint8_t brightness = 80;  /* % */
  bool backlightOn = true;
  bool invert = false; /* user setting, applied on top of the board default */
  bool rotate180 = false;
  bool autoBrightness = false;
  uint16_t sleepMinutes = 0;
  bool wakeOnHand = false; /* wake when the light sensor sees a hand's shadow */
  uint16_t handThreshold = 20; /* rise of the raw reading that counts as a hand */
} cfg;

static bool sleeping = false;
static bool wakeLatch = false;
static uint32_t lastActivity = 0;
static uint8_t lightPct = 0;
static float lightSmooth = -1;
#define LDR_DARK_MIN 300
static uint16_t lightRaw = 0;
static uint16_t ldrDark = LDR_DARK_MIN;
/* Wake on approach: while the screen is dark, a hand near the sensor makes the
   reading rise quickly above its slow-moving baseline. */
#define HAND_PERIOD_MS 100
#define HAND_SETTLE_MS 2000 /* ignore readings while the backlight dies out */
static float handBase = -1;
static uint8_t handHits = 0;
static uint32_t darkSince = 0;
static int clients = 0;
static bool stateDirty = true;

/* ---------- small texts (FR/EN) ---------- */
static const char *tr(const char *fr, const char *en) { return lang == "fr" ? fr : en; }

/* ---------- display / touch ---------- */
static void flushCb(lv_disp_drv_t *drv, const lv_area_t *area, lv_color_t *px) {
  uint32_t w = area->x2 - area->x1 + 1;
  uint32_t h = area->y2 - area->y1 + 1;
  tft.startWrite();
  tft.setAddrWindow(area->x1, area->y1, w, h);
  tft.pushColors((uint16_t *)&px->full, w * h, true);
  tft.endWrite();
  lv_disp_flush_ready(drv);
}

static void applyBacklight() {
  uint8_t pct = (sleeping || !cfg.backlightOn) ? 0 : cfg.brightness;
  if (pct > 0 && cfg.autoBrightness && lightSmooth >= 0) {
    /* Dim down to 25 % of the set brightness in the dark. */
    float factor = 0.25f + 0.75f * (lightSmooth / 100.0f);
    pct = (uint8_t)max(3.0f, pct * factor);
  }
  ledcWrite(CH_BACKLIGHT, (uint32_t)pct * 255 / 100);
}

static void wakeScreen() {
  lastActivity = millis();
  if (sleeping || !cfg.backlightOn) {
    sleeping = false;
    cfg.backlightOn = true;
    applyBacklight();
    stateDirty = true;
  }
}

static void touchCb(lv_indev_drv_t *, lv_indev_data_t *data) {
  bool touched = ts.tirqTouched() && ts.touched();
  if (!touched) {
    data->state = LV_INDEV_STATE_REL;
    wakeLatch = false;
    return;
  }
  /* The first touch on a dark screen only wakes it up. */
  if (sleeping || !cfg.backlightOn) {
    wakeScreen();
    wakeLatch = true;
  }
  lastActivity = millis();
  if (wakeLatch) {
    data->state = LV_INDEV_STATE_REL;
    return;
  }
  TS_Point p = ts.getPoint();
  int x = map(p.x, TOUCH_X_MIN, TOUCH_X_MAX, 0, 319);
  int y = map(p.y, TOUCH_Y_MIN, TOUCH_Y_MAX, 0, 239);
  data->point.x = constrain(x, 0, 319);
  data->point.y = constrain(y, 0, 239);
  data->state = LV_INDEV_STATE_PR;
}

static void applyOrientation() {
  uint8_t r = cfg.rotate180 ? 3 : 1;
  tft.setRotation(r);
  ts.setRotation(r);
  tft.invertDisplay(cfg.invert != (bool)CYD_DEFAULT_INVERT);
  lv_obj_invalidate(lv_scr_act());
}

static void setLed(uint8_t r, uint8_t g, uint8_t b) {
  /* The RGB LED is active low. */
  ledcWrite(CH_LED_R, 255 - r);
  ledcWrite(CH_LED_G, 255 - g);
  ledcWrite(CH_LED_B, 255 - b);
}

/* ---------- settings ---------- */
static void loadSettings() {
  prefs.begin("cyd", false);
  cfg.brightness = prefs.getUChar("bl", 80);
  cfg.invert = prefs.getBool("inv", false);
  cfg.rotate180 = prefs.getBool("rot", false);
  cfg.autoBrightness = prefs.getBool("abl", false);
  cfg.sleepMinutes = prefs.getUShort("slp", 0);
  cfg.wakeOnHand = prefs.getBool("hnd", false);
  cfg.handThreshold = prefs.getUShort("hth", 20);
  lang = prefs.getString("lang", "fr");
}

/* ---------- messages to Home Assistant ---------- */
static void sendJson(JsonDocument &doc) {
  if (clients <= 0) return;
  String out;
  serializeJson(doc, out);
  ws.broadcastTXT(out);
}

static void sendHello(uint8_t num) {
  JsonDocument doc;
  doc["t"] = "hello";
  doc["id"] = deviceId;
  doc["fw"] = FW_VERSION;
  doc["model"] = CYD_MODEL;
  doc["env"] = CYD_ENV; /* firmware file to use for updates from Home Assistant */
  doc["w"] = 320;
  doc["h"] = 240;
  String out;
  serializeJson(doc, out);
  ws.sendTXT(num, out);
}

static void sendState() {
  JsonDocument doc;
  doc["t"] = "state";
  doc["on"] = cfg.backlightOn && !sleeping;
  doc["bl"] = cfg.brightness;
  doc["page"] = ui_current_page();
  doc["light"] = lightPct;
  doc["light_raw"] = lightRaw;
  sendJson(doc);
  stateDirty = false;
}

static void onPress(int page, int tile) {
  lastActivity = millis();
  JsonDocument doc;
  doc["t"] = "press";
  doc["p"] = page;
  doc["i"] = tile;
  sendJson(doc);
}

static void onPage(int page) {
  lastActivity = millis();
  stateDirty = true;
}

/* A setting changed on the screen's settings page. */
static void onSetting(const char *key, int value, bool final) {
  lastActivity = millis();
  if (!strcmp(key, "bl")) {
    cfg.brightness = constrain(value, 1, 100);
    cfg.backlightOn = true;
    applyBacklight();
    if (final) {
      prefs.putUChar("bl", cfg.brightness);
      stateDirty = true; /* Home Assistant reads the new level from the state message */
    }
    return;
  }
  JsonDocument doc;
  doc["t"] = "set";
  if (!strcmp(key, "abl")) {
    cfg.autoBrightness = value != 0;
    prefs.putBool("abl", cfg.autoBrightness);
    applyBacklight();
    doc["abl"] = cfg.autoBrightness;
  } else if (!strcmp(key, "slp")) {
    cfg.sleepMinutes = max(0, value);
    prefs.putUShort("slp", cfg.sleepMinutes);
    doc["slp"] = cfg.sleepMinutes;
  } else if (!strcmp(key, "hnd")) {
    cfg.wakeOnHand = value != 0;
    prefs.putBool("hnd", cfg.wakeOnHand);
    doc["hnd"] = cfg.wakeOnHand;
  } else {
    return;
  }
  sendJson(doc); /* kept in the integration options */
}

static void syncSettings() {
  ui_settings_sync(cfg.brightness, cfg.autoBrightness, cfg.sleepMinutes, cfg.wakeOnHand);
  ui_set_info(FW_VERSION, WiFi.localIP().toString().c_str()); /* settings page, Information card */
}

static void showWaiting() {
  String l1 = String(tr("En attente de Home Assistant", "Waiting for Home Assistant"));
  String l2 = deviceId + "\n" + WiFi.localIP().toString() + "\n" + tr("Ajoutez l'appareil dans Home Assistant : il est détecté automatiquement.",
                                                                     "Add the device in Home Assistant: it is discovered automatically.");
  ui_show_message("CYD Display", l1.c_str(), l2.c_str());
}

/* ---------- messages from Home Assistant ---------- */
static void handleMessage(uint8_t *payload, size_t len) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  const char *t = doc["t"] | "";

  if (!strcmp(t, "cfg")) {
    cfg.invert = doc["inv"] | cfg.invert;
    cfg.rotate180 = doc["rot"] | cfg.rotate180;
    cfg.autoBrightness = doc["abl"] | cfg.autoBrightness;
    cfg.sleepMinutes = doc["slp"] | cfg.sleepMinutes;
    cfg.wakeOnHand = doc["hnd"] | cfg.wakeOnHand;
    cfg.handThreshold = constrain((int)(doc["hth"] | (int)cfg.handThreshold), 5, 500);
    prefs.putBool("hnd", cfg.wakeOnHand);
    prefs.putUShort("hth", cfg.handThreshold);
    lang = (const char *)(doc["lang"] | lang.c_str());
    prefs.putBool("inv", cfg.invert);
    prefs.putBool("rot", cfg.rotate180);
    prefs.putBool("abl", cfg.autoBrightness);
    prefs.putUShort("slp", cfg.sleepMinutes);
    prefs.putString("lang", lang);
    applyOrientation();
    applyBacklight();
    syncSettings();
  } else if (!strcmp(t, "icon")) {
    icons_put(doc["k"] | "", doc["s"] | 0, doc["d"] | "");
  } else if (!strcmp(t, "layout")) {
    ui_build(doc);
    syncSettings();
    stateDirty = true;
  } else if (!strcmp(t, "upd")) {
    ui_update(doc);
  } else if (!strcmp(t, "hdr")) {
    ui_set_header(doc["r"] | "");
  } else if (!strcmp(t, "page")) {
    ui_show_page(doc["p"] | 0);
    wakeScreen();
    stateDirty = true;
  } else if (!strcmp(t, "bl")) {
    bool on = doc["on"] | true;
    if (doc["v"].is<int>()) {
      cfg.brightness = constrain(doc["v"].as<int>(), 1, 100);
      prefs.putUChar("bl", cfg.brightness);
    }
    if (on) {
      wakeScreen();
    } else {
      cfg.backlightOn = false;
    }
    applyBacklight();
    syncSettings();
    stateDirty = true;
  } else if (!strcmp(t, "led")) {
    setLed(doc["r"] | 0, doc["g"] | 0, doc["b"] | 0);
  } else if (!strcmp(t, "restart")) {
    delay(200);
    ESP.restart();
  }
}

static void wsEvent(uint8_t num, WStype_t type, uint8_t *payload, size_t len) {
  switch (type) {
    case WStype_CONNECTED:
      clients++;
      sendHello(num);
      stateDirty = true;
      break;
    case WStype_DISCONNECTED:
      if (clients > 0) clients--;
      if (clients == 0) ui_set_header(tr("Home Assistant déconnecté", "Home Assistant disconnected"));
      break;
    case WStype_TEXT:
      handleMessage(payload, len);
      break;
    default:
      break;
  }
}

/* ---------- web page (status + firmware update) ---------- */
static void setupHttp() {
  http.on("/", HTTP_GET, []() {
    String html =
        "<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>CYD Display</title><style>body{font-family:sans-serif;background:#111;color:#e1e1e1;padding:20px}"
        "input,button{font-size:16px;margin-top:8px}</style></head><body><h2>CYD Display</h2><p>";
    html += deviceId + "<br>Firmware " FW_VERSION " &middot; " CYD_MODEL "<br>";
    html += String("Home Assistant : ") + (clients > 0 ? "OK" : "-");
    html += "</p><h3>Mise &agrave; jour / Update</h3>"
            "<form method='POST' action='/update' enctype='multipart/form-data'>"
            "<input type='file' name='firmware' accept='.bin'><br><button>Envoyer / Upload</button></form>"
            "</body></html>";
    http.send(200, "text/html", html);
  });
  http.on(
      "/update", HTTP_POST,
      []() {
        http.sendHeader("Connection", "close");
        http.send(200, "text/plain", Update.hasError() ? "FAIL" : "OK, restart...");
        delay(500);
        ESP.restart();
      },
      []() {
        HTTPUpload &up = http.upload();
        if (up.status == UPLOAD_FILE_START) {
          ui_show_message(tr("Mise à jour", "Updating"), tr("Ne pas débrancher", "Do not unplug"), "");
          lv_timer_handler();
          Update.begin(UPDATE_SIZE_UNKNOWN);
        } else if (up.status == UPLOAD_FILE_WRITE) {
          Update.write(up.buf, up.currentSize);
        } else if (up.status == UPLOAD_FILE_END) {
          Update.end(true);
        }
      });
  http.begin();
}

/* ---------- setup / loop ---------- */
static void pumpUi(int ms) {
  uint32_t until = millis() + ms;
  while ((int32_t)(until - millis()) > 0) {
    lv_timer_handler();
    delay(5);
  }
}

void setup() {
  Serial.begin(115200);
  loadSettings();

  uint64_t mac = ESP.getEfuseMac(); /* byte 0 is the first byte of the MAC address */
  char id[32];
  snprintf(id, sizeof(id), "cyd-display-%02x%02x%02x", (uint8_t)(mac >> 24), (uint8_t)(mac >> 32), (uint8_t)(mac >> 40));
  deviceId = id;

  ledcSetup(CH_BACKLIGHT, 5000, 8);
  ledcAttachPin(PIN_BACKLIGHT, CH_BACKLIGHT);
  ledcSetup(CH_LED_R, 5000, 8);
  ledcAttachPin(PIN_LED_R, CH_LED_R);
  ledcSetup(CH_LED_G, 5000, 8);
  ledcAttachPin(PIN_LED_G, CH_LED_G);
  ledcSetup(CH_LED_B, 5000, 8);
  ledcAttachPin(PIN_LED_B, CH_LED_B);
  setLed(0, 0, 0);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_LDR, ADC_0db);
  pinMode(PIN_BOOT, INPUT_PULLUP);

  tft.begin();
  touchSpi.begin(TOUCH_CLK, TOUCH_MISO, TOUCH_MOSI, TOUCH_CS);
  ts.begin(touchSpi);

  lv_init();
  lv_disp_draw_buf_init(&drawBuf, buf1, nullptr, 320 * 24);
  static lv_disp_drv_t dispDrv;
  lv_disp_drv_init(&dispDrv);
  dispDrv.hor_res = 320;
  dispDrv.ver_res = 240;
  dispDrv.flush_cb = flushCb;
  dispDrv.draw_buf = &drawBuf;
  lv_disp_drv_register(&dispDrv);
  static lv_indev_drv_t indevDrv;
  lv_indev_drv_init(&indevDrv);
  indevDrv.type = LV_INDEV_TYPE_POINTER;
  indevDrv.read_cb = touchCb;
  lv_indev_drv_register(&indevDrv);

  applyOrientation();
  applyBacklight();
  ui_init(onPress, onPage);
  ui_set_setting_cb(onSetting);

  /* Hold BOOT for 3 s at power-up to forget the Wi-Fi network. */
  WiFiManager wm;
  if (digitalRead(PIN_BOOT) == LOW) {
    ui_show_message("Wi-Fi", tr("Maintenez BOOT pour effacer le Wi-Fi", "Keep BOOT pressed to erase Wi-Fi"), "");
    pumpUi(3000);
    if (digitalRead(PIN_BOOT) == LOW) {
      wm.resetSettings();
      ui_show_message("Wi-Fi", tr("Wi-Fi effacé", "Wi-Fi erased"), "");
      pumpUi(1000);
    }
  }

  String ap = "CYD-Display-" + deviceId.substring(deviceId.length() - 6);
  String l1 = String(tr("Connectez-vous au réseau Wi-Fi ", "Connect to the Wi-Fi network ")) + ap;
  ui_show_message("Wi-Fi", tr("Connexion...", "Connecting..."), "");
  pumpUi(100);
  wm.setTitle("CYD Display");
  wm.setHostname(deviceId.c_str());
  wm.setAPCallback([&](WiFiManager *) {
    ui_show_message("Wi-Fi", l1.c_str(), tr("puis choisissez votre réseau dans la page qui s'ouvre.",
                                            "then choose your network on the page that opens."));
    pumpUi(100);
  });
  wm.setConnectTimeout(30);
  if (!wm.autoConnect(ap.c_str())) {
    ESP.restart();
  }

  MDNS.begin(deviceId.c_str());
  MDNS.addService("cyd-display", "tcp", WS_PORT);
  MDNS.addServiceTxt("cyd-display", "tcp", "id", deviceId);
  MDNS.addServiceTxt("cyd-display", "tcp", "fw", FW_VERSION);
  MDNS.addServiceTxt("cyd-display", "tcp", "model", CYD_MODEL);
  MDNS.addService("http", "tcp", 80);

  ws.begin();
  ws.onEvent(wsEvent);
  ws.enableHeartbeat(15000, 3000, 2);
  setupHttp();

  showWaiting();
  lastActivity = millis();
}

static void checkHand(uint32_t now) {
  static uint32_t lastHand = 0;
  bool dark = sleeping || !cfg.backlightOn;
  if (!cfg.wakeOnHand || !dark) {
    darkSince = 0;
    handBase = -1;
    handHits = 0;
    return;
  }
  if (!darkSince) darkSince = now;
  if (now - darkSince < HAND_SETTLE_MS || now - lastHand < HAND_PERIOD_MS) return;
  lastHand = now;
  uint32_t sum = 0;
  for (int i = 0; i < 4; i++) sum += analogRead(PIN_LDR);
  float raw = sum / 4.0f;
  if (handBase < 0) {
    handBase = raw;
    return;
  }
  float rise = raw - handBase;
  if (rise > cfg.handThreshold) {
    if (++handHits >= 2) { /* two readings in a row: not a glitch */
      handHits = 0;
      wakeScreen();
    }
    return; /* keep the baseline while the shadow is there */
  }
  handHits = 0;
  handBase = handBase * 0.95f + raw * 0.05f; /* follows slow changes (daylight) */
}

void loop() {
  static uint32_t lastSlow = 0;
  static uint32_t lastState = 0;

  lv_timer_handler();
  ws.loop();
  http.handleClient();

  uint32_t now = millis();
  checkHand(now);
  if (now - lastSlow >= 1000) {
    lastSlow = now;
    /* The LDR reads ~0 in bright light and only a few hundred when covered,
       far from the 0-4095 ADC range: scale on the darkest value seen so far
       (at least LDR_DARK_MIN) instead of the full range. */
    uint32_t sum = 0;
    for (int i = 0; i < 8; i++) sum += analogRead(PIN_LDR);
    lightRaw = (uint16_t)(sum / 8);
    if (lightRaw > ldrDark) ldrDark = lightRaw;
    float light = 100.0f - (lightRaw * 100.0f / ldrDark);
    if (light < 0) light = 0;
    lightSmooth = lightSmooth < 0 ? light : lightSmooth * 0.7f + light * 0.3f;
    uint8_t pct = (uint8_t)lroundf(lightSmooth);
    if (abs((int)pct - (int)lightPct) >= 3) stateDirty = true;
    lightPct = pct;

    if (cfg.sleepMinutes > 0 && !sleeping && now - lastActivity > (uint32_t)cfg.sleepMinutes * 60000UL) {
      sleeping = true;
      stateDirty = true;
    }
    applyBacklight();

    if (clients == 0 && !ui_message_visible() && ui_page_count() == 0) showWaiting();
  }

  if (clients > 0 && (stateDirty || now - lastState >= 30000)) {
    lastState = now;
    sendState();
  }
  delay(2);
}
