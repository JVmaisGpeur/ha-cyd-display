"""Shared test helpers: fake Home Assistant, fake screen link, fictional scenario.

Fictional values only (charte : aucune donnée personnelle).
"""
from __future__ import annotations

import asyncio
import base64
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "stubs"))
sys.path.insert(0, str(ROOT / "custom_components"))

from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

import cyd_display  # noqa: E402,F401
from cyd_display import mdi  # noqa: E402
from cyd_display.const import CONF_DEVICE_ID  # noqa: E402
from cyd_display.display import CydDisplay  # noqa: E402

DEVICE_ID = "cyd-display-000001"


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("ok -", msg)


class FakeClient:
    """Records what the integration sends to the screen."""

    def __init__(self):
        self.sent: list[dict] = []
        self.connected = True
        self.host = "192.0.2.10"

    async def async_send(self, data):
        if not self.connected:
            return False
        self.sent.append(data)
        return True

    def of(self, kind):
        return [m for m in self.sent if m.get("t") == kind]


class FakeRenderer:
    """Real MDI rendering when MDI_DIR points to a MaterialDesign-Webfont copy,
    otherwise a plain disc (enough for the logic tests)."""

    def __init__(self):
        self.codes = None
        mdi_dir = os.environ.get("MDI_DIR")
        if mdi_dir:
            base = pathlib.Path(mdi_dir)
            self.font = str(base / "fonts" / "materialdesignicons-webfont.ttf")
            text = (base / "scss" / "_variables.scss").read_text(encoding="utf-8")
            self.codes = {m[1]: int(m[2], 16) for m in mdi._CODE_RE.finditer(text)}
        self.calls = []

    async def async_render(self, icon, size):
        self.calls.append((icon, size))
        if not icon or not icon.startswith("mdi:"):
            return None
        if self.codes is not None:
            code = self.codes.get(icon[4:])
            return None if code is None else mdi._render(self.font, code, size)
        c = (size - 1) / 2
        data = bytes(255 if (x - c) ** 2 + (y - c) ** 2 <= (size / 2.6) ** 2 else 0
                     for y in range(size) for x in range(size))
        return base64.b64encode(data).decode()


OPTIONS = {
    "energy": {
        "enabled": True,
        "battery_soc": "sensor.batterie_niveau",
        "battery_power": "sensor.batterie_puissance",
        "solar_power": "sensor.solaire_puissance",
        "home_power": "sensor.maison_puissance",
        "grid_power": "sensor.reseau_puissance",
    },
    "pages": [
        {
            "title": "Lumières et appareils",
            "icon": "mdi:lightbulb-group",
            "tiles": [
                {"entity_id": "light.salon"},
                {"entity_id": "light.cuisine"},
                {"entity_id": "switch.chauffe_eau", "name": "Chauffe-eau", "icon": "mdi:water-boiler", "color": "deep-orange"},
                {"entity_id": "climate.clim", "name": "Clim"},
            ],
        }
    ],
    "display": {"header_entity": "sensor.temperature_exterieure"},
}

TRANSLATIONS = {
    "component.light.entity_component._.state.on": "Allumé",
    "component.light.entity_component._.state.off": "Éteint",
    "component.switch.entity_component._.state.on": "Activé",
    "component.switch.entity_component._.state.off": "Désactivé",
    "component.climate.entity_component._.state.off": "Arrêt",
    "component.climate.entity_component._.state.cool": "Froid",
}


def make_hass() -> HomeAssistant:
    hass = HomeAssistant()
    hass.translations = dict(TRANSLATIONS)
    s = hass.states
    s.set("sensor.batterie_niveau", "78", {"unit_of_measurement": "%"})
    s.set("sensor.batterie_puissance", "620", {"unit_of_measurement": "W"})
    s.set("sensor.solaire_puissance", "2.4", {"unit_of_measurement": "kW"})
    s.set("sensor.maison_puissance", "850", {"unit_of_measurement": "W"})
    s.set("sensor.reseau_puissance", "0", {"unit_of_measurement": "W"})
    s.set("light.salon", "on", {"friendly_name": "Salon", "brightness": 204})
    s.set("light.cuisine", "off", {"friendly_name": "Cuisine"})
    s.set("switch.chauffe_eau", "on", {"friendly_name": "Prise chauffe-eau"})
    s.set("climate.clim", "off", {"friendly_name": "Climatisation", "current_temperature": 20.5})
    s.set("sensor.temperature_exterieure", "4.2", {"unit_of_measurement": "°C"})
    return hass


def make_display(hass=None, options=None, renderer=None):
    hass = hass or make_hass()
    entry = ConfigEntry(
        {"host": "192.0.2.10", "port": 81, CONF_DEVICE_ID: DEVICE_ID},
        options if options is not None else OPTIONS,
    )
    display = CydDisplay(hass, entry, renderer or FakeRenderer())
    display.client = FakeClient()
    display._build_pages()
    return hass, entry, display


def run(coro):
    return asyncio.run(coro)
