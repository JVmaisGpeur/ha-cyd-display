"""Page shown on the screen."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CydPageSelect(entry.runtime_data, "page")])


class CydPageSelect(CydEntity, SelectEntity):
    """Choose the page displayed (also follows touches on the screen)."""

    @property
    def options(self) -> list[str]:
        return self._display.page_titles

    @property
    def current_option(self) -> str | None:
        titles = self._display.page_titles
        page = self._display.device_state.get("page")
        if isinstance(page, int) and 0 <= page < len(titles):
            return titles[page]
        return None

    async def async_select_option(self, option: str) -> None:
        titles = self._display.page_titles
        if option in titles:
            await self._display.async_send_command({"t": "page", "p": titles.index(option)})
