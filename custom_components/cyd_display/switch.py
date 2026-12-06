"""Display settings shown as switches, kept in the integration options."""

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
    display = entry.runtime_data
    async_add_entities([CydOptionSwitch(display, "auto_brightness"), CydOptionSwitch(display, "wake_on_hand")])


class CydOptionSwitch(CydEntity, SwitchEntity):
    """Same setting as in Configurer → Réglages d'affichage (key = option name)."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        return bool(self._display.display_option(self._attr_translation_key, False))

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._display.set_display_option(self._attr_translation_key, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._display.set_display_option(self._attr_translation_key, False)
        self.async_write_ha_state()
