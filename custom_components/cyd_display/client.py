"""WebSocket link between Home Assistant and the screen."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import json
import logging
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .text import screen_message

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 10


class CannotConnect(Exception):
    """The screen could not be reached."""


async def async_probe(hass: HomeAssistant, host: str, port: int) -> dict[str, Any]:
    """Connect once and return the screen's hello message."""
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(CONNECT_TIMEOUT):
            async with session.ws_connect(f"ws://{host}:{port}/") as ws:
                async for msg in ws:
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        break
                    data = json.loads(msg.data)
                    if data.get("t") == "hello" and data.get("id"):
                        return data
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as err:
        raise CannotConnect from err
    raise CannotConnect


class CydClient:
    """Keeps a WebSocket connection to the screen, reconnecting as needed."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        on_message: Callable[[dict[str, Any]], Awaitable[None]],
        on_connection: Callable[[bool], Awaitable[None]],
    ) -> None:
        self.hass = hass
        self.host = host
        self.port = port
        self._on_message = on_message
        self._on_connection = on_connection
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._task: asyncio.Task | None = None
        self._closing = False
        self._send_lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    def start(self) -> None:
        self._closing = False
        self._task = self.hass.async_create_background_task(
            self._run(), f"cyd_display {self.host}"
        )

    async def async_stop(self) -> None:
        self._closing = True
        if self._ws is not None:
            await self._ws.close()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def async_send(self, data: dict[str, Any]) -> bool:
        if not self.connected:
            return False
        payload = json.dumps(screen_message(data), separators=(",", ":"), ensure_ascii=False)
        async with self._send_lock:
            try:
                assert self._ws is not None
                await self._ws.send_str(payload)
            except (aiohttp.ClientError, ConnectionError, RuntimeError) as err:
                _LOGGER.debug("Send to %s failed: %s", self.host, err)
                return False
        return True

    async def _run(self) -> None:
        session = async_get_clientsession(self.hass)
        delay = 5
        while not self._closing:
            try:
                async with asyncio.timeout(CONNECT_TIMEOUT):
                    ws = await session.ws_connect(
                        f"ws://{self.host}:{self.port}/", heartbeat=30
                    )
            except (aiohttp.ClientError, TimeoutError, OSError) as err:
                _LOGGER.debug("Screen %s unreachable: %s", self.host, err)
            else:
                delay = 5
                self._ws = ws
                _LOGGER.debug("Connected to screen %s", self.host)
                try:
                    await self._on_connection(True)
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            break
                        try:
                            data = json.loads(msg.data)
                        except ValueError:
                            continue
                        try:
                            await self._on_message(data)
                        except Exception:  # noqa: BLE001
                            _LOGGER.exception("Error handling message from screen")
                except (aiohttp.ClientError, OSError) as err:
                    _LOGGER.debug("Connection to %s lost: %s", self.host, err)
                finally:
                    self._ws = None
                    await ws.close()
                    if not self._closing:
                        await self._on_connection(False)
            if self._closing:
                break
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
