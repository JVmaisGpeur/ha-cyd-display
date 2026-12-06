"""CYD Display: a touch screen for Home Assistant on the ESP32-2432S028."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .display import CydDisplay
from .mdi import IconRenderer

PLATFORMS = [
    Platform.BUTTON,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]

type CydConfigEntry = ConfigEntry[CydDisplay]


async def async_setup_entry(hass: HomeAssistant, entry: CydConfigEntry) -> bool:
    """Set up a screen."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if "renderer" not in domain_data:
        domain_data["renderer"] = IconRenderer(hass)

    display = CydDisplay(hass, entry, domain_data["renderer"])
    entry.runtime_data = display

    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, display.device_id)},
        name=entry.title,
        manufacturer="Sunton",
        model="ESP32-2432S028",
        configuration_url=f"http://{entry.data[CONF_HOST]}/",
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await display.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: CydConfigEntry) -> None:
    await entry.runtime_data.async_options_updated()


async def async_unload_entry(hass: HomeAssistant, entry: CydConfigEntry) -> bool:
    """Unload a screen."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
