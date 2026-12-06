"""Backlight and RGB LED of the screen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    display = entry.runtime_data
    async_add_entities([CydBacklight(display, "backlight"), CydLed(display, "led")])


class CydBacklight(CydEntity, LightEntity):
    """Screen backlight: off = screen asleep."""

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    @property
    def is_on(self) -> bool | None:
        return self._display.device_state.get("on")

    @property
    def brightness(self) -> int | None:
        pct = self._display.device_state.get("bl")
        return None if pct is None else round(pct * 255 / 100)

    async def async_turn_on(self, **kwargs: Any) -> None:
        msg: dict[str, Any] = {"t": "bl", "on": True}
        if ATTR_BRIGHTNESS in kwargs:
            msg["v"] = max(1, round(kwargs[ATTR_BRIGHTNESS] * 100 / 255))
        await self._display.async_send_command(msg)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._display.async_send_command({"t": "bl", "on": False})


class CydLed(CydEntity, LightEntity):
    """RGB LED on the back of the board."""

    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, display, key: str) -> None:
        super().__init__(display, key)
        self._rgb: tuple[int, int, int] = (255, 255, 255)
        self._bri = 255
        self._on = False

    @property
    def is_on(self) -> bool:
        return self._on

    @property
    def brightness(self) -> int:
        return self._bri

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        return self._rgb

    async def _async_apply(self) -> None:
        if self._on:
            r, g, b = (round(c * self._bri / 255) for c in self._rgb)
        else:
            r = g = b = 0
        self._display.led = (r, g, b)
        await self._display.async_send_command({"t": "led", "r": r, "g": g, "b": b})
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_RGB_COLOR in kwargs:
            self._rgb = tuple(kwargs[ATTR_RGB_COLOR])  # type: ignore[assignment]
        if ATTR_BRIGHTNESS in kwargs:
            self._bri = kwargs[ATTR_BRIGHTNESS]
        self._on = True
        await self._async_apply()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._on = False
        await self._async_apply()
