"""Minimal aiohttp stub."""


class ClientError(Exception):
    pass


class WSMsgType:
    TEXT = 1
    BINARY = 2
    CLOSED = 8
    ERROR = 258


class ClientTimeout:
    def __init__(self, total=None):
        self.total = total


class ClientWebSocketResponse:
    closed = False
