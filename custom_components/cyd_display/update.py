"""Firmware update of the screen from Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CydConfigEntry
from .entity import CydEntity
from .firmware import (
    asset_name,
    async_install,
    async_latest_release,
    firmware_env,
    version_tuple,
)

SCAN_INTERVAL = timedelta(hours=6)


async def async_setup_entry(
    hass: HomeAssistant, entry: CydConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([CydFirmwareUpdate(entry.runtime_data, "firmware")], update_before_add=True)


class CydFirmwareUpdate(CydEntity, UpdateEntity):
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.INSTALL | UpdateEntityFeature.RELEASE_NOTES
    _attr_should_poll = True  # checks GitHub every SCAN_INTERVAL

    def __init__(self, display, key: str) -> None:
        super().__init__(display, key)
        self._release: dict[str, Any] | None = None
        self._attr_in_progress = False

    @property
    def installed_version(self) -> str | None:
        return self._display.hello.get("fw")

    def _asset_url(self) -> str | None:
        env = firmware_env(self._display.hello)
        if not self._release or not env:
            return None
        return self._release["assets"].get(asset_name(env))

    @property
    def latest_version(self) -> str | None:
        if self._release and self._asset_url():
            return self._release["version"]
        return self.installed_version  # nothing to install for this board

    @property
    def release_url(self) -> str | None:
        return self._release.get("url") if self._release else None

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        latest, installed = version_tuple(latest_version), version_tuple(installed_version)
        if latest is None:
            return False
        return installed is None or latest > installed  # "dev" builds can be updated

    async def async_release_notes(self) -> str | None:
        return self._release.get("notes") if self._release else None

    async def async_update(self) -> None:
        if (release := await async_latest_release(self.hass)) is not None:
            self._release = release

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        url = self._asset_url()
        if url is None:
            await self.async_update()
            url = self._asset_url()
        if url is None:
            raise HomeAssistantError("Aucun firmware pour cet écran / no firmware for this screen")
        self._attr_in_progress = True
        self.async_write_ha_state()
        try:
            await async_install(self.hass, self._display.client.host, url)
        finally:
            # The screen restarts; its hello message brings the new version.
            self._attr_in_progress = False
            self.async_write_ha_state()
