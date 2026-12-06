"""Automatic brightness on/off, kept in the integration options."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CydAutoBrightness(entry.runtime_data, "auto_brightness")])


class CydAutoBrightness(CydEntity, SwitchEntity):
    """Same setting as « Luminosité automatique » in Configurer → Réglages d'affichage."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        return bool(self._display.display_option("auto_brightness", False))

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._display.set_display_option("auto_brightness", True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._display.set_display_option("auto_brightness", False)
        self.async_write_ha_state()
