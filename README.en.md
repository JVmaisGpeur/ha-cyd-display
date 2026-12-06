# CYD Display

🇫🇷 [Version française](README.md)

Turn the **ESP32-2432S028** touch screen (the *Cheap Yellow Display*) into a small Home Assistant control panel styled like the app: rounded tiles, MDI icons, dark theme.

Everything is set up **from Home Assistant** (desktop or mobile app), with no YAML and no recompiling: the screen holds no configuration, the integration sends it the layout, the icons and live values.

![Screenshots (simulator)](docs/page_energie.png) ![Screenshots (simulator)](docs/page_tuiles.png)

## Features

- **Energy page**: battery gauge (level and charge/discharge power), solar production, home consumption, grid power. Shown as cards or as an **animated flow** (dots move in the direction of the power).
- **Tile pages**: up to 4 tiles per page, 7 pages maximum. A touch toggles a light or switch, runs a scene or script, presses a button. Sensors are displayed.
- **Bottom bar** to switch pages, or swipe left/right.
- Sleep after a delay, automatic brightness from the board's light sensor.
- Header: clock, an optional sensor (short codes such as the tariff period shown in capitals: HC / HP) and optional Tempo colour dots for today and tomorrow.
- Optional on-screen **Settings** page: brightness, automatic brightness and sleep delay.

## Hardware

| Board | How to recognise it | Firmware |
|---|---|---|
| Original ESP32-2432S028R | a single micro-USB port | `cyd` |
| "2 USB" variant | USB-C + micro-USB | `cyd_2usb` |

If the colours look like a negative, turn on **Invert colours** in the display settings.

## Installation

1. **Flash the screen** with the web installer (`https://jvmaisgpeur.github.io/ha-cyd-display/`, Chrome or Edge on a computer) or with PlatformIO (`cd firmware && pio run -e cyd -t upload`). Hold **BOOT** while plugging in if flashing does not start.
2. **Wi-Fi**: on first boot, connect to the `CYD-Display-xxxxxx` network and choose your Wi-Fi. Hold **BOOT** for 3 s at power-up to change networks later.
3. **Integration**: HACS → ⋮ → **Custom repositories** → `https://github.com/JVmaisGpeur/ha-cyd-display` (Integration), install **CYD Display**, restart Home Assistant. The screen is **discovered automatically** (Settings → Devices & services, "Discovered"), only after that restart and within a minute or two; otherwise add the integration and enter the IP address shown on the screen.

## Configuration

Settings → Devices & services → CYD Display → **Configure**: energy page, add/edit/remove tile pages (entity, name, icon and colour per tile), display settings, then **Save and close**. The screen updates right away.

## Entities

**Backlight** (light), **LED** (RGB light), **Page shown** (select), **Ambient light** (sensor, raw reading in the `raw` attribute), **Restart** (button), **Screen firmware** (update: one-click install of the latest firmware), **Automatic brightness** (switch), **Brightness** (slider), **Sleep after** (minutes, 0 = never; a touch wakes the screen), **Wake on hand approach** (switch) with its **Approach detection threshold** (rise of the raw light reading, default 20; lower = more sensitive). Each tile press also fires the `cyd_display_tile_pressed` event (`device_id`, `page`, `tile`, `entity_id`).

## Known limitations (v1.0.0)

- Icons are rendered by Home Assistant from the Material Design Icons font, downloaded once (about 1 MB) and cached. Without Internet access on first start, the screen works without icons and retries every 10 minutes.
- The touch panel is resistive: a firm press (fingernail) is more accurate.
- Home Assistant talks to the screen unencrypted on the local network (WebSocket, port 81). `http://<screen address>/` shows the status and accepts a firmware update (`*-update.bin` from the releases).

## License

MIT © JVmaisGpeur. Roboto font: SIL OFL 1.1. Material Design Icons: Apache 2.0.
