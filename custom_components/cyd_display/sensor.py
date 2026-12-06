"""Ambient light measured by the screen's light sensor."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CydLightSensor(entry.runtime_data, "ambient_light")])


class CydLightSensor(CydEntity, SensorEntity):
    """Relative ambient light (0 = dark, 100 = bright)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return self._display.device_state.get("light")
