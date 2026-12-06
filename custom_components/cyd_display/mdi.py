"""Render Material Design Icons as small alpha masks for the screen.

The screen cannot hold the whole MDI font, so Home Assistant renders only
the icons that are used and sends them as base64 8-bit alpha bitmaps.
The MDI font is downloaded once and cached in the configuration folder.
"""

from __future__ import annotations

import asyncio
import base64
from functools import lru_cache
import logging
from pathlib import Path
import re
import time

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

MDI_VERSION = "7.4.47"
_BASE = f"https://cdn.jsdelivr.net/npm/@mdi/font@{MDI_VERSION}"
FONT_URL = f"{_BASE}/fonts/materialdesignicons-webfont.ttf"
MAP_URL = f"{_BASE}/scss/_variables.scss"
RETRY_DELAY = 600

_CODE_RE = re.compile(r'"([a-z0-9-]+)":\s*([0-9A-Fa-f]{4,6})')


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


@lru_cache(maxsize=8)
def _font(path: str, size: int):
    from PIL import ImageFont  # noqa: PLC0415

    return ImageFont.truetype(path, size)


def _render(path: str, code: int, size: int) -> str:
    from PIL import Image, ImageDraw  # noqa: PLC0415

    img = Image.new("L", (size, size), 0)
    ImageDraw.Draw(img).text(
        (size / 2, size / 2), chr(code), font=_font(path, size), fill=255, anchor="mm"
    )
    return base64.b64encode(img.tobytes()).decode()


class IconRenderer:
    """Shared renderer (one per Home Assistant instance)."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._dir = Path(hass.config.path(".storage", "cyd_display_mdi"))
        self._codes: dict[str, int] | None = None
        self._font_path: Path | None = None
        self._lock = asyncio.Lock()
        self._retry_at = 0.0
        self._cache: dict[tuple[str, int], str] = {}

    async def _async_ensure(self) -> bool:
        async with self._lock:
            if self._codes is not None:
                return True
            if time.monotonic() < self._retry_at:
                return False
            font = self._dir / f"mdi-{MDI_VERSION}.ttf"
            codes_file = self._dir / f"mdi-{MDI_VERSION}.scss"
            try:
                exists = await self.hass.async_add_executor_job(
                    lambda: font.exists() and codes_file.exists()
                )
                if not exists:
                    session = async_get_clientsession(self.hass)
                    for url, path in ((FONT_URL, font), (MAP_URL, codes_file)):
                        async with session.get(
                            url, timeout=aiohttp.ClientTimeout(total=60)
                        ) as resp:
                            resp.raise_for_status()
                            data = await resp.read()
                        await self.hass.async_add_executor_job(_write, path, data)
                text = await self.hass.async_add_executor_job(
                    codes_file.read_text, "utf-8"
                )
                codes = {m[1]: int(m[2], 16) for m in _CODE_RE.finditer(text)}
                if not codes:
                    raise ValueError("empty icon map")
            except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as err:
                _LOGGER.warning(
                    "Material Design Icons unavailable, the screen will show no icons "
                    "for now (%s). Retrying in %s s",
                    err,
                    RETRY_DELAY,
                )
                self._retry_at = time.monotonic() + RETRY_DELAY
                return False
            self._codes = codes
            self._font_path = font
            return True

    async def async_render(self, icon: str | None, size: int) -> str | None:
        """Return the base64 alpha mask of an ``mdi:`` icon, or None."""
        if not icon or not icon.startswith("mdi:"):
            return None
        key = (icon, size)
        if key in self._cache:
            return self._cache[key]
        if not await self._async_ensure():
            return None
        assert self._codes is not None and self._font_path is not None
        code = self._codes.get(icon[4:])
        if code is None:
            _LOGGER.debug("Unknown icon %s", icon)
            return None
        data = await self.hass.async_add_executor_job(
            _render, str(self._font_path), code, size
        )
        self._cache[key] = data
        return data
