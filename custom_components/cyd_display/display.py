"""Builds the screen layout from the options and keeps it up to date."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_HOST,
    CONF_PORT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .client import CydClient
from .const import (
    CARD_COLORS,
    CARD_ICONS,
    COLORS,
    CONF_DEVICE_ID,
    DEFAULT_PORT,
    DOMAIN,
    DOMAIN_COLORS,
    DOMAIN_ICONS,
    EVENT_TILE_PRESSED,
    ICON_CARD,
    ICON_NAV,
    ICON_TILE,
    MAX_PAGES,
    HAND_THRESHOLD_DEFAULT,
    NAV_ICON_ENERGY,
    NAV_ICON_SETTINGS,
    NAV_ICON_TILES,
    OPT_DISPLAY,
    OPT_ENERGY,
    OPT_PAGES,
    SCREEN_TEXT,
    SLEEP_STEPS,
    TEMPO_COLORS,
    TEMPO_UNKNOWN,
    TILES_PER_PAGE,
)
from .mdi import IconRenderer

_LOGGER = logging.getLogger(__name__)

OFF_STATES = {
    "off",
    "closed",
    "locked",
    "idle",
    "standby",
    "paused",
    "not_home",
    "docked",
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    "",
}
TOGGLE_DOMAINS = {
    "light",
    "switch",
    "input_boolean",
    "fan",
    "cover",
    "climate",
    "media_player",
    "automation",
    "siren",
    "humidifier",
    "water_heater",
    "vacuum",
}
POWER_FACTORS = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}


def _float(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    try:
        return float(state.state)
    except ValueError:
        return None


class CydDisplay:
    """One screen: connection, layout and live values."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, renderer: IconRenderer
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.renderer = renderer
        self.device_id: str = entry.data[CONF_DEVICE_ID]
        self.signal = f"{DOMAIN}_{entry.entry_id}_update"
        self.client = CydClient(
            hass,
            entry.data[CONF_HOST],
            entry.data.get(CONF_PORT, DEFAULT_PORT),
            self._async_on_message,
            self._async_on_connection,
        )
        self.device_state: dict[str, Any] = {}
        self.hello: dict[str, Any] = {}
        self.led: tuple[int, int, int] = (0, 0, 0)
        self.pages: list[dict[str, Any]] = []
        self._sent_icons: set[str] = set()
        self._tile_icons: dict[tuple[int, int], str] = {}
        self._tr: dict[str, str] = {}
        self._settings_only = False
        self._unsubs: list[Callable[[], None]] = []
        self._pending: Callable[[], None] | None = None

    # ------------------------------------------------------------------ setup

    @property
    def connected(self) -> bool:
        return self.client.connected

    @property
    def page_titles(self) -> list[str]:
        titles: list[str] = []
        for page in self.pages:
            title = page["title"]
            while title in titles:
                title += " "
            titles.append(title)
        return titles

    async def async_start(self) -> None:
        self._build_pages()
        self._subscribe()
        self.client.start()

    async def async_stop(self) -> None:
        self._unsubscribe()
        await self.client.async_stop()

    async def async_options_updated(self) -> None:
        """Rebuild the pages after the options flow, without reconnecting."""
        if self._settings_only:
            # Brightness / sleep changed from an entity or the screen: no new layout,
            # so the screen stays on its current page.
            self._settings_only = False
            async_dispatcher_send(self.hass, self.signal)
            if self.connected:
                await self._async_send_cfg()
            return
        self._unsubscribe()
        self._build_pages()
        self._subscribe()
        async_dispatcher_send(self.hass, self.signal)
        if self.connected:
            await self._async_push_all()

    def _lang(self) -> str:
        return "fr" if (self.hass.config.language or "").startswith("fr") else "en"

    def _text(self, key: str) -> str:
        return SCREEN_TEXT[self._lang()][key]

    def _build_pages(self) -> None:
        opts = self.entry.options
        pages: list[dict[str, Any]] = []
        energy = opts.get(OPT_ENERGY, {})
        if energy.get("enabled") and any(
            energy.get(k)
            for k in ("battery_soc", "battery_power", "solar_power", "home_power", "grid_power")
        ):
            pages.append(
                {
                    "type": "energy",
                    "title": energy.get("title") or self._text("energy"),
                    "nav": NAV_ICON_ENERGY,
                    "cfg": energy,
                }
            )
        settings_page = bool(opts.get(OPT_DISPLAY, {}).get("settings_page", False))
        max_tiles_pages = MAX_PAGES - (1 if settings_page else 0)
        for idx, page in enumerate(opts.get(OPT_PAGES, [])):
            if len(pages) >= max_tiles_pages:
                break
            tiles = list(page.get("tiles", []))[:TILES_PER_PAGE]
            tiles += [{}] * (TILES_PER_PAGE - len(tiles))
            pages.append(
                {
                    "type": "tiles",
                    "title": page.get("title") or f"{self._text('page')} {idx + 1}",
                    "nav": page.get("icon") or NAV_ICON_TILES,
                    "tiles": tiles,
                }
            )
        if settings_page:
            pages.append({"type": "settings", "title": self._text("settings"), "nav": NAV_ICON_SETTINGS})
        self.pages = pages

    def _watched_entities(self) -> set[str]:
        ids: set[str] = set()
        for page in self.pages:
            if page["type"] == "energy":
                cfg = page["cfg"]
                for key in ("battery_soc", "battery_power", "solar_power", "home_power", "grid_power"):
                    if cfg.get(key):
                        ids.add(cfg[key])
            elif page["type"] == "tiles":
                ids.update(t["entity_id"] for t in page["tiles"] if t.get("entity_id"))
        display = self.entry.options.get(OPT_DISPLAY, {})
        for key in ("header_entity", "tempo_today", "tempo_tomorrow"):
            if display.get(key):
                ids.add(display[key])
        return ids

    def _subscribe(self) -> None:
        if ids := self._watched_entities():
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(ids), self._on_state_event)
            )
        self._unsubs.append(
            async_track_time_change(self.hass, self._on_minute, second=0)
        )

    def _unsubscribe(self) -> None:
        while self._unsubs:
            self._unsubs.pop()()
        if self._pending:
            self._pending()
            self._pending = None

    # ------------------------------------------------------- device messages

    async def _async_on_connection(self, connected: bool) -> None:
        if not connected:
            self._sent_icons.clear()
        async_dispatcher_send(self.hass, self.signal)

    async def _async_on_message(self, data: dict[str, Any]) -> None:
        kind = data.get("t")
        if kind == "hello":
            self.hello = data
            self._update_device_registry(data)
            async_dispatcher_send(self.hass, self.signal)
            await self._async_push_all()
        elif kind == "state":
            self.device_state = data
            async_dispatcher_send(self.hass, self.signal)
        elif kind == "press":
            await self._async_press(int(data.get("p", -1)), int(data.get("i", -1)))
        elif kind == "set":
            # A setting changed on the screen's own settings page.
            if "abl" in data:
                self.set_display_option("auto_brightness", bool(data["abl"]))
            if "slp" in data:
                self.set_display_option("sleep_minutes", max(0, int(data["slp"])))
            if "hnd" in data:
                self.set_display_option("wake_on_hand", bool(data["hnd"]))

    def _update_device_registry(self, hello: dict[str, Any]) -> None:
        registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(registry, self.entry.entry_id):
            if (DOMAIN, self.device_id) not in device.identifiers:
                continue
            registry.async_update_device(
                device.id,
                sw_version=hello.get("fw"),
                model=hello.get("model"),
            )

    # ----------------------------------------------------------- push logic

    async def _async_send_icon(self, icon: str | None, size: int) -> str | None:
        """Make sure the screen has the icon, return its key."""
        if not icon:
            return None
        key = f"{icon}@{size}"
        if key in self._sent_icons:
            return key
        data = await self.renderer.async_render(icon, size)
        if data is None:
            return None
        if await self.client.async_send({"t": "icon", "k": key, "s": size, "d": data}):
            self._sent_icons.add(key)
            return key
        return None

    async def _async_send_cfg(self) -> None:
        display = self.entry.options.get(OPT_DISPLAY, {})
        await self.client.async_send(
            {
                "t": "cfg",
                "inv": bool(display.get("invert_colors", False)),
                "rot": bool(display.get("rotate_180", False)),
                "abl": bool(display.get("auto_brightness", False)),
                "slp": int(display.get("sleep_minutes", 0)),
                "hnd": bool(display.get("wake_on_hand", False)),
                "hth": int(display.get("hand_threshold", HAND_THRESHOLD_DEFAULT)),
                "lang": self._lang(),
            }
        )

    async def _async_push_all(self) -> None:
        """Send settings, icons, layout and values (on connect or new options)."""
        self._build_pages()  # default titles follow the current language
        await self._async_send_cfg()
        await self._async_load_translations()

        layout_pages: list[dict[str, Any]] = []
        self._tile_icons.clear()
        for p_idx, page in enumerate(self.pages):
            nav = await self._async_send_icon(page["nav"], ICON_NAV)
            entry: dict[str, Any] = {"type": page["type"], "title": page["title"], "nav": nav or ""}
            if page["type"] == "energy":
                cfg = page["cfg"]
                entry["gauge_label"] = self._text("battery")
                entry["style"] = cfg.get("style", "cards")
                entry["battery"] = bool(cfg.get("battery_soc") or cfg.get("battery_power"))
                cards = []
                for c_idx, (key, label) in enumerate(
                    (("solar_power", "solar"), ("home_power", "home"), ("grid_power", "grid"))
                ):
                    icon = await self._async_send_icon(CARD_ICONS[c_idx], ICON_CARD)
                    cards.append(
                        {
                            "label": self._text(label) if cfg.get(key) else "",
                            "icon": icon or "",
                            "color": CARD_COLORS[c_idx],
                        }
                    )
                entry["cards"] = cards
            elif page["type"] == "settings":
                entry["labels"] = {
                    "bl": self._text("brightness"),
                    "abl": self._text("auto_brightness"),
                    "slp": self._text("sleep"),
                    "never": self._text("never"),
                    "hnd": self._text("wake_hand"),
                    "info": self._text("info"),
                    "version": self._text("version"),
                    "ip": self._text("ip"),
                }
                entry["steps"] = list(SLEEP_STEPS)
            else:
                tiles = []
                for t_idx, tile in enumerate(page["tiles"]):
                    if not tile.get("entity_id"):
                        tiles.append({})
                        continue
                    icon_name = self._tile_icon(tile)
                    key = await self._async_send_icon(icon_name, ICON_TILE)
                    self._tile_icons[(p_idx, t_idx)] = icon_name
                    tiles.append(
                        {
                            "name": self._tile_name(tile),
                            "icon": key or "",
                            "color": self._tile_color(tile),
                        }
                    )
                entry["tiles"] = tiles
            layout_pages.append(entry)

        await self.client.async_send(
            {
                "t": "layout",
                "pages": layout_pages,
                "start": 0,
                "empty_title": self._text("empty_title"),
                "empty_text": self._text("empty_text"),
            }
        )
        await self.client.async_send({"t": "led", "r": self.led[0], "g": self.led[1], "b": self.led[2]})
        await self._async_send_values()

    async def _async_load_translations(self) -> None:
        entity_ids = {
            t["entity_id"]
            for page in self.pages
            if page["type"] == "tiles"
            for t in page["tiles"]
            if t.get("entity_id")
        }
        if header := self.entry.options.get(OPT_DISPLAY, {}).get("header_entity"):
            entity_ids.add(header)
        domains = {e.split(".")[0] for e in entity_ids}
        registry = er.async_get(self.hass)
        platforms = {
            entry.platform
            for e in entity_ids
            if (entry := registry.async_get(e)) is not None and getattr(entry, "platform", None)
        }
        tr: dict[str, str] = {}
        language = self.hass.config.language
        if domains:
            tr.update(await async_get_translations(self.hass, language, "entity_component", domains))
        if platforms:
            # States of integration entities, e.g. a tariff period "hc" → "Heures creuses".
            tr.update(await async_get_translations(self.hass, language, "entity", platforms))
        self._tr = tr

    def _entity_state_text(self, state: State) -> str | None:
        entry = er.async_get(self.hass).async_get(state.entity_id)
        if entry is None or not getattr(entry, "translation_key", None):
            return None
        return self._tr.get(
            f"component.{entry.platform}.entity.{state.domain}.{entry.translation_key}.state.{state.state}"
        )

    async def _async_send_values(self) -> None:
        for p_idx, page in enumerate(self.pages):
            if page["type"] == "energy":
                msg = self._energy_values(p_idx, page["cfg"])
            elif page["type"] == "tiles":
                msg = await self._async_tile_values(p_idx, page["tiles"])
            else:
                continue
            await self.client.async_send(msg)
        await self.client.async_send({"t": "hdr", "r": self._header_text()})

    @callback
    def _on_state_event(self, event: Event) -> None:
        if self._pending is None:
            self._pending = async_call_later(self.hass, 0.3, self._async_flush)

    async def _async_flush(self, _now: datetime) -> None:
        self._pending = None
        if self.connected:
            await self._async_send_values()

    @callback
    def _on_minute(self, _now: datetime) -> None:
        if self.connected:
            self.hass.async_create_task(
                self.client.async_send({"t": "hdr", "r": self._header_text()})
            )

    # ------------------------------------------------------------- formatting

    def _num(self, value: float, decimals: int = 0) -> str:
        text = f"{value:.{decimals}f}"
        return text.replace(".", ",") if self._lang() == "fr" else text

    def _power_w(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        value = _float(state)
        if value is None or state is None:
            return None
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, "W")
        return value * POWER_FACTORS.get(unit, 1.0)

    def _fmt_power(self, watts: float | None, signed: bool = False) -> str:
        if watts is None:
            return "—"
        sign = ""
        if signed and round(watts) != 0:
            sign = "+ " if watts > 0 else "− "
        value = abs(watts) if signed else watts
        if abs(value) < 1000:
            return f"{sign}{round(value)} W"
        return f"{sign}{self._num(value / 1000, 1)} kW"

    def _energy_values(self, p_idx: int, cfg: dict[str, Any]) -> dict[str, Any]:
        soc = _float(self.hass.states.get(cfg["battery_soc"])) if cfg.get("battery_soc") else None
        power = self._power_w(cfg.get("battery_power"))
        if power is not None and cfg.get("battery_invert"):
            power = -power
        if soc is None:
            color = COLORS["grey"]
        elif soc >= 50:
            color = COLORS["green"]
        elif soc >= 20:
            color = COLORS["orange"]
        else:
            color = COLORS["red"]
        if power is None:
            sub = ""
        elif abs(power) < 5:
            sub = self._text("idle")
        else:
            sub = self._fmt_power(power, signed=True)
        grid = self._power_w(cfg.get("grid_power"))
        if grid is not None and cfg.get("grid_invert"):
            grid = -grid
        solar = self._power_w(cfg.get("solar_power"))
        home = self._power_w(cfg.get("home_power"))
        msg = {
            "t": "upd",
            "p": p_idx,
            "gauge": {
                "pct": round(soc) if soc is not None else 0,
                "text": f"{round(soc)} %" if soc is not None else "—",
                "sub": sub,
                "color": color,
            },
            "cards": [self._fmt_power(solar), self._fmt_power(home), self._fmt_power(grid)],
        }
        if cfg.get("style") == "flow":
            # Watts for the animation: s solar, g grid (+ import), b battery (+ charging)
            msg["flow"] = {
                k: round(v) if v is not None else 0
                for k, v in (("s", solar), ("g", grid), ("b", power))
            }
        return msg

    def _tile_name(self, tile: dict[str, Any]) -> str:
        if tile.get("name"):
            return tile["name"]
        state = self.hass.states.get(tile["entity_id"])
        return state.name if state else tile["entity_id"]

    def _tile_icon(self, tile: dict[str, Any]) -> str:
        if tile.get("icon"):
            return tile["icon"]
        entity_id = tile["entity_id"]
        state = self.hass.states.get(entity_id)
        if state and state.attributes.get("icon"):
            return state.attributes["icon"]
        if (entry := er.async_get(self.hass).async_get(entity_id)) and (
            entry.icon or entry.original_icon
        ):
            return entry.icon or entry.original_icon  # type: ignore[return-value]
        return DOMAIN_ICONS.get(entity_id.split(".")[0], "mdi:help-circle-outline")

    def _tile_color(self, tile: dict[str, Any]) -> str:
        name = tile.get("color") or "auto"
        if name == "auto":
            name = DOMAIN_COLORS.get(tile["entity_id"].split(".")[0], "light-blue")
        return COLORS.get(name, COLORS["light-blue"])

    def _state_text(self, state: State | None) -> str:
        if state is None or state.state == STATE_UNAVAILABLE:
            return self._text("unavailable")
        domain = state.domain
        if domain == "sensor":
            unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            value = _float(state)
            if value is not None:
                decimals = 0 if value == int(value) or abs(value) >= 100 else 1
                text = self._num(value, decimals)
            else:
                text = self._entity_state_text(state) or state.state
            return f"{text} {unit}" if unit else text
        device_class = state.attributes.get("device_class") or "_"
        text = (
            self._tr.get(f"component.{domain}.entity_component.{device_class}.state.{state.state}")
            or self._tr.get(f"component.{domain}.entity_component._.state.{state.state}")
            or state.state
        )
        extra = None
        if domain == "light" and state.state == "on" and state.attributes.get("brightness"):
            extra = f"{round(state.attributes['brightness'] * 100 / 255)} %"
        elif domain == "climate" and state.attributes.get("current_temperature") is not None:
            extra = f"{self._num(float(state.attributes['current_temperature']), 1)} °"
        elif domain == "cover" and state.attributes.get("current_position") is not None:
            extra = f"{state.attributes['current_position']} %"
        elif domain == "fan" and state.state == "on" and state.attributes.get("percentage"):
            extra = f"{state.attributes['percentage']} %"
        return f"{text} · {extra}" if extra else text

    def _is_active(self, state: State | None) -> bool:
        if state is None:
            return False
        if state.domain == "sensor":
            return state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        if state.domain in ("scene", "script", "button", "input_button"):
            return state.domain == "script" and state.state == "on"
        return state.state not in OFF_STATES

    async def _async_tile_values(self, p_idx: int, tiles: list[dict[str, Any]]) -> dict[str, Any]:
        items = []
        for t_idx, tile in enumerate(tiles):
            if not tile.get("entity_id"):
                continue
            state = self.hass.states.get(tile["entity_id"])
            item: dict[str, Any] = {
                "i": t_idx,
                "on": self._is_active(state),
                "state": self._state_text(state),
            }
            icon_name = self._tile_icon(tile)
            if icon_name != self._tile_icons.get((p_idx, t_idx)):
                if key := await self._async_send_icon(icon_name, ICON_TILE):
                    item["k"] = key
                    self._tile_icons[(p_idx, t_idx)] = icon_name
            items.append(item)
        return {"t": "upd", "p": p_idx, "tiles": items}

    def _header_text(self) -> str:
        display = self.entry.options.get(OPT_DISPLAY, {})
        parts = []
        if display.get("show_clock", True):
            parts.append(dt_util.now().strftime("%H:%M"))
        if entity_id := display.get("header_entity"):
            state = self.hass.states.get(entity_id)
            if state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                parts.append(self._header_state_text(state))
        # "#" starts a colour command in the header label: keep it out of the texts.
        parts = [p.replace("#", "") for p in parts]
        dots = [self._tempo_dot(display.get(k)) for k in ("tempo_today", "tempo_tomorrow") if display.get(k)]
        if dots:
            parts.append(" ".join(f"{color} ●#" for color in dots))
        return " · ".join(parts)

    def _header_state_text(self, state: State) -> str:
        """Short codes such as a tariff period are shown in capitals (hc → HC)."""
        raw = state.state
        if (
            state.domain == "sensor"
            and _float(state) is None
            and not state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            and len(raw) <= 5
            and raw.replace("_", "").isalpha()
        ):
            return raw.replace("_", " ").upper()
        return self._state_text(state)

    def _tempo_dot(self, entity_id: str) -> str:
        """Colour of a Tempo day sensor (bleu / blanc / rouge, any case)."""
        state = self.hass.states.get(entity_id)
        value = (state.state if state else "").lower()
        for word, color in TEMPO_COLORS.items():
            if word in value:
                return color
        return TEMPO_UNKNOWN

    # ---------------------------------------------------------------- actions

    async def _async_press(self, p_idx: int, t_idx: int) -> None:
        if not (0 <= p_idx < len(self.pages)) or self.pages[p_idx]["type"] != "tiles":
            return
        tiles = self.pages[p_idx]["tiles"]
        if not (0 <= t_idx < len(tiles)) or not tiles[t_idx].get("entity_id"):
            return
        entity_id: str = tiles[t_idx]["entity_id"]
        domain = entity_id.split(".")[0]
        self.hass.bus.async_fire(
            EVENT_TILE_PRESSED,
            {"device_id": self.device_id, "page": p_idx, "tile": t_idx, "entity_id": entity_id},
        )
        state = self.hass.states.get(entity_id)
        if domain in TOGGLE_DOMAINS:
            service_domain, service = "homeassistant", "toggle"
        elif domain in ("scene", "script"):
            service_domain, service = domain, "turn_on"
        elif domain in ("button", "input_button"):
            service_domain, service = domain, "press"
        elif domain == "lock":
            service_domain = domain
            service = "unlock" if state is not None and state.state == "locked" else "lock"
        else:
            return  # sensors and other read-only entities
        await self.hass.services.async_call(
            service_domain, service, {"entity_id": entity_id}, blocking=False
        )

    def display_option(self, key: str, default: Any = None) -> Any:
        return self.entry.options.get(OPT_DISPLAY, {}).get(key, default)

    def set_display_option(self, key: str, value: Any) -> None:
        """Change one display setting, as Configurer → Réglages d'affichage does."""
        options = dict(self.entry.options)
        if options.get(OPT_DISPLAY, {}).get(key) == value and key in options.get(OPT_DISPLAY, {}):
            return
        options[OPT_DISPLAY] = {**options.get(OPT_DISPLAY, {}), key: value}
        self._settings_only = key in ("auto_brightness", "sleep_minutes", "wake_on_hand", "hand_threshold")
        # The update listener then pushes the new settings to the screen.
        self.hass.config_entries.async_update_entry(self.entry, options=options)

    async def async_send_command(self, data: dict[str, Any]) -> None:
        await self.client.async_send(data)
