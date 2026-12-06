"""Backlight brightness as a slider."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .const import HAND_THRESHOLD_DEFAULT
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    display = entry.runtime_data
    async_add_entities(
        [
            CydBrightness(display, "brightness"),
            CydSleepDelay(display, "sleep_minutes"),
            CydHandThreshold(display, "hand_threshold"),
        ]
    )


class CydBrightness(CydEntity, NumberEntity):
    """Backlight level. With automatic brightness on, it is the level in full light."""

    _attr_native_min_value = 5
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> int | None:
        return self._display.device_state.get("bl")

    async def async_set_native_value(self, value: float) -> None:
        await self._display.async_send_command({"t": "bl", "on": True, "v": round(value)})


class CydSleepDelay(CydEntity, NumberEntity):
    """Minutes without touch before the screen goes dark (0 = never). A touch wakes it."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 240
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> int:
        return int(self._display.display_option("sleep_minutes", 0))

    async def async_set_native_value(self, value: float) -> None:
        self._display.set_display_option("sleep_minutes", int(value))
        self.async_write_ha_state()


class CydHandThreshold(CydEntity, NumberEntity):
    """Wake on approach: rise of the raw light reading that wakes the screen.

    Lower = more sensitive. Compare with the ``raw`` attribute of the ambient light sensor.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 5
    _attr_native_max_value = 500
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> int:
        return int(self._display.display_option("hand_threshold", HAND_THRESHOLD_DEFAULT))

    async def async_set_native_value(self, value: float) -> None:
        self._display.set_display_option("hand_threshold", int(value))
        self.async_write_ha_state()
