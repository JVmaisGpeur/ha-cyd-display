"""Base entity for CYD Display."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .display import CydDisplay


class CydEntity(Entity):
    """Entity attached to one screen."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, display: CydDisplay, key: str) -> None:
        self._display = display
        self._attr_translation_key = key
        self._attr_unique_id = f"{display.device_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, display.device_id)})

    @property
    def available(self) -> bool:
        return self._display.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._display.signal, self.async_write_ha_state)
        )
