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


class FormData:
    def __init__(self):
        self.fields = []

    def add_field(self, name, value, filename=None, content_type=None):
        self.fields.append((name, value, filename, content_type))
