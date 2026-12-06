"""Config and options flows for CYD Display."""

from __future__ import annotations

import copy
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

try:
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
except ImportError:  # Home Assistant < 2025.1
    from homeassistant.components.zeroconf import ZeroconfServiceInfo  # type: ignore[no-redef]

from .client import CannotConnect, async_probe
from .const import (
    COLOR_OPTIONS,
    CONF_DEVICE_ID,
    DEFAULT_PORT,
    DOMAIN,
    MAX_PAGES,
    OPT_DISPLAY,
    HAND_THRESHOLD_DEFAULT,
    OPT_ENERGY,
    OPT_PAGES,
    TILES_PER_PAGE,
)

ENERGY_SENSORS = ("battery_soc", "battery_power", "solar_power", "home_power", "grid_power")


def _title(device_id: str) -> str:
    return f"CYD Display {device_id.removeprefix('cyd-display-')}"


def _suggested(value: Any) -> dict[str, Any]:
    return {"suggested_value": value} if value not in (None, "") else {}


class CydConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a screen."""

    VERSION = 1

    def __init__(self) -> None:
        self._host: str | None = None
        self._port = DEFAULT_PORT
        self._device_id: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                hello = await async_probe(self.hass, host, DEFAULT_PORT)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(hello["id"])
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=_title(hello["id"]),
                    data={CONF_HOST: host, CONF_PORT: DEFAULT_PORT, CONF_DEVICE_ID: hello["id"]},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): TextSelector()}),
            errors=errors,
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        host = discovery_info.host
        if ":" in host:
            return self.async_abort(reason="ipv6_not_supported")
        device_id = discovery_info.properties.get("id") or discovery_info.hostname.split(".")[0]
        await self.async_set_unique_id(device_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        self._host = host
        self._port = discovery_info.port or DEFAULT_PORT
        self._device_id = device_id
        self.context["title_placeholders"] = {"name": _title(device_id)}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._device_id is not None
        if user_input is not None:
            return self.async_create_entry(
                title=_title(self._device_id),
                data={CONF_HOST: self._host, CONF_PORT: self._port, CONF_DEVICE_ID: self._device_id},
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={"name": _title(self._device_id), "host": self._host or ""},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> CydOptionsFlow:
        return CydOptionsFlow()


class CydOptionsFlow(OptionsFlow):
    """Configure the pages from the UI (desktop or mobile app)."""

    def __init__(self) -> None:
        self._opts: dict[str, Any] | None = None
        self._edit_idx: int | None = None

    @property
    def opts(self) -> dict[str, Any]:
        if self._opts is None:
            self._opts = copy.deepcopy(dict(self.config_entry.options))
            self._opts.setdefault(OPT_ENERGY, {})
            self._opts.setdefault(OPT_PAGES, [])
            self._opts.setdefault(OPT_DISPLAY, {})
        return self._opts

    def _summary(self) -> str:
        lines = []
        energy = self.opts[OPT_ENERGY]
        if energy.get("enabled") and any(energy.get(k) for k in ENERGY_SENSORS):
            lines.append(f"⚡ {energy.get('title') or 'Énergie / Energy'}")
        for idx, page in enumerate(self.opts[OPT_PAGES]):
            count = sum(1 for t in page.get("tiles", []) if t.get("entity_id"))
            lines.append(f"▦ {page.get('title') or f'Page {idx + 1}'} ({count}/{TILES_PER_PAGE})")
        return "\n".join(f"- {line}" for line in lines) if lines else "-"

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu = ["energy"]
        settings_page = 1 if self.opts[OPT_DISPLAY].get("settings_page") else 0
        if len(self.opts[OPT_PAGES]) < MAX_PAGES - 1 - settings_page:
            menu.append("add_page")
        if self.opts[OPT_PAGES]:
            menu += ["edit_page", "remove_page"]
        menu += ["display", "save"]
        return self.async_show_menu(
            step_id="init",
            menu_options=menu,
            description_placeholders={"summary": self._summary()},
        )

    async def async_step_save(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_create_entry(data=self.opts)

    # ---------------------------------------------------------------- energy

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        cur = self.opts[OPT_ENERGY]
        if user_input is not None:
            self.opts[OPT_ENERGY] = {k: v for k, v in user_input.items() if v not in (None, "")}
            return await self.async_step_init()
        sensor = EntitySelector(EntitySelectorConfig(domain="sensor"))
        schema: dict[Any, Any] = {
            vol.Optional("enabled", default=cur.get("enabled", True)): BooleanSelector(),
            vol.Optional("title", description=_suggested(cur.get("title"))): TextSelector(),
            vol.Optional("style", default=cur.get("style", "cards")): SelectSelector(
                SelectSelectorConfig(options=["cards", "flow"], translation_key="energy_style", mode="list")
            ),
        }
        for key in ENERGY_SENSORS:
            schema[vol.Optional(key, description=_suggested(cur.get(key)))] = sensor
            if key == "battery_power":
                schema[vol.Optional("battery_invert", default=cur.get("battery_invert", False))] = BooleanSelector()
            if key == "grid_power":
                schema[vol.Optional("grid_invert", default=cur.get("grid_invert", False))] = BooleanSelector()
        return self.async_show_form(step_id="energy", data_schema=vol.Schema(schema))

    # ----------------------------------------------------------------- pages

    def _page_choices(self) -> SelectSelector:
        return SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=str(i), label=p.get("title") or f"Page {i + 1}")
                    for i, p in enumerate(self.opts[OPT_PAGES])
                ],
                mode=SelectSelectorMode.LIST,
            )
        )

    async def async_step_add_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._edit_idx = None
        return await self.async_step_page()

    async def async_step_edit_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._edit_idx = int(user_input["page"])
            return await self.async_step_page()
        return self.async_show_form(
            step_id="edit_page",
            data_schema=vol.Schema({vol.Required("page"): self._page_choices()}),
        )

    async def async_step_remove_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            idx = int(user_input["page"])
            if 0 <= idx < len(self.opts[OPT_PAGES]):
                self.opts[OPT_PAGES].pop(idx)
            return await self.async_step_init()
        return self.async_show_form(
            step_id="remove_page",
            data_schema=vol.Schema({vol.Required("page"): self._page_choices()}),
        )

    async def async_step_page(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        pages = self.opts[OPT_PAGES]
        cur: dict[str, Any] = (
            pages[self._edit_idx]
            if self._edit_idx is not None and self._edit_idx < len(pages)
            else {}
        )
        tiles = list(cur.get("tiles", []))
        tiles += [{}] * (TILES_PER_PAGE - len(tiles))
        errors: dict[str, str] = {}

        if user_input is not None:
            new_tiles = []
            for n in range(1, TILES_PER_PAGE + 1):
                data = user_input.get(f"tile_{n}") or {}
                tile = {k: v for k, v in data.items() if v not in (None, "", "auto")}
                new_tiles.append(tile if tile.get("entity_id") else {})
            if not any(new_tiles):
                errors["base"] = "no_tiles"
            else:
                page = {
                    "title": (user_input.get("title") or "").strip(),
                    "icon": user_input.get("icon") or "",
                    "tiles": new_tiles,
                }
                if self._edit_idx is not None and self._edit_idx < len(pages):
                    pages[self._edit_idx] = page
                else:
                    pages.append(page)
                return await self.async_step_init()

        schema: dict[Any, Any] = {
            vol.Optional("title", description=_suggested(cur.get("title"))): TextSelector(),
            vol.Optional("icon", description=_suggested(cur.get("icon"))): IconSelector(),
        }
        for n, tile in enumerate(tiles[:TILES_PER_PAGE], start=1):
            tile_schema = vol.Schema(
                {
                    vol.Optional("entity_id", description=_suggested(tile.get("entity_id"))): EntitySelector(
                        EntitySelectorConfig()
                    ),
                    vol.Optional("name", description=_suggested(tile.get("name"))): TextSelector(),
                    vol.Optional("icon", description=_suggested(tile.get("icon"))): IconSelector(),
                    vol.Optional("color", default=tile.get("color", "auto")): SelectSelector(
                        SelectSelectorConfig(
                            options=COLOR_OPTIONS,
                            translation_key="color",
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            )
            schema[vol.Required(f"tile_{n}")] = section(
                tile_schema, {"collapsed": n > 1 and not tile.get("entity_id")}
            )
        return self.async_show_form(
            step_id="page", data_schema=vol.Schema(schema), errors=errors
        )

    # --------------------------------------------------------------- display

    async def async_step_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        cur = self.opts[OPT_DISPLAY]
        if user_input is not None:
            data = {k: v for k, v in user_input.items() if v not in (None, "")}
            for key in ("sleep_minutes", "hand_threshold"):
                if key in data:
                    data[key] = int(data[key])
            self.opts[OPT_DISPLAY] = data
            return await self.async_step_init()
        schema = vol.Schema(
            {
                vol.Optional("show_clock", default=cur.get("show_clock", True)): BooleanSelector(),
                vol.Optional("header_entity", description=_suggested(cur.get("header_entity"))): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional("tempo_today", description=_suggested(cur.get("tempo_today"))): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional("tempo_tomorrow", description=_suggested(cur.get("tempo_tomorrow"))): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional("settings_page", default=cur.get("settings_page", False)): BooleanSelector(),
                vol.Optional("sleep_minutes", default=cur.get("sleep_minutes", 0)): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=240, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="min"
                    )
                ),
                vol.Optional("wake_on_hand", default=cur.get("wake_on_hand", False)): BooleanSelector(),
                vol.Optional("hand_threshold", default=cur.get("hand_threshold", HAND_THRESHOLD_DEFAULT)): NumberSelector(
                    NumberSelectorConfig(min=5, max=500, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Optional("auto_brightness", default=cur.get("auto_brightness", False)): BooleanSelector(),
                vol.Optional("invert_colors", default=cur.get("invert_colors", False)): BooleanSelector(),
                vol.Optional("rotate_180", default=cur.get("rotate_180", False)): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="display", data_schema=schema)
