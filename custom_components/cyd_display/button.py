"""Restart button."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CydRestartButton(entry.runtime_data, "restart")])


class CydRestartButton(CydEntity, ButtonEntity):
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self._display.async_send_command({"t": "restart"})
