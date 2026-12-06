"""Screen firmware: latest release on GitHub and installation over the network.

The release attaches one update file per board (``cyd-display-<env>-update.bin``).
Installing downloads that file and sends it to the screen's web update page
(``POST http://<screen>/update``, the same form as in a browser).
"""

from __future__ import annotations

from typing import Any
import re

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

RELEASES_URL = "https://api.github.com/repos/JVmaisGpeur/ha-cyd-display/releases/latest"
FIRMWARE_ENVS = ("cyd", "cyd_2usb")
MIN_SIZE = 100_000  # a firmware image is well above 1 MB; smaller means an error page


def firmware_env(hello: dict[str, Any]) -> str | None:
    """Board variant of the screen, from its hello message."""
    env = hello.get("env")
    if env in FIRMWARE_ENVS:
        return env
    model = hello.get("model") or ""  # firmware 1.0.x does not send "env"
    if not model:
        return None
    return "cyd_2usb" if "2 USB" in model else "cyd"


def asset_name(env: str) -> str:
    return f"cyd-display-{env}-update.bin"


def version_tuple(version: str | None) -> tuple[int, ...] | None:
    """(1, 2, 3) for "1.2.3" or "v1.2.3"; None for "dev" or anything else."""
    if not version or not (m := re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())):
        return None
    return tuple(int(x) for x in m.groups())


async def async_latest_release(hass: HomeAssistant) -> dict[str, Any] | None:
    """Latest release: version, notes, page and download links of the update files."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            RELEASES_URL,
            headers={"Accept": "application/vnd.github+json"},
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return None
    tag = data.get("tag_name") or ""
    if version_tuple(tag) is None:
        return None
    return {
        "version": tag.lstrip("v"),
        "notes": data.get("body") or "",
        "url": data.get("html_url"),
        "assets": {
            a["name"]: a["browser_download_url"]
            for a in data.get("assets", [])
            if a.get("name") and a.get("browser_download_url")
        },
    }


async def async_install(hass: HomeAssistant, host: str, url: str) -> None:
    """Download the update file and send it to the screen, which then restarts."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=120)) as resp:
            if resp.status != 200:
                raise HomeAssistantError(f"Téléchargement impossible / download failed ({resp.status})")
            image = await resp.read()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Téléchargement impossible / download failed: {err}") from err
    if len(image) < MIN_SIZE:
        raise HomeAssistantError("Fichier de firmware invalide / invalid firmware file")

    form = aiohttp.FormData()
    form.add_field("firmware", image, filename=url.rsplit("/", 1)[-1], content_type="application/octet-stream")
    try:
        async with session.post(
            f"http://{host}/update", data=form, timeout=aiohttp.ClientTimeout(total=180)
        ) as resp:
            text = await resp.text()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Envoi à l'écran impossible / upload to the screen failed: {err}") from err
    if resp.status != 200 or not text.startswith("OK"):
        raise HomeAssistantError(f"L'écran a refusé le firmware / the screen rejected the firmware ({text[:60]})")
