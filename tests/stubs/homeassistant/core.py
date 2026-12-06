"""Fake Home Assistant core: states, services, bus, executor."""
import asyncio


def callback(func):
    return func


class State:
    def __init__(self, entity_id, state, attributes=None):
        self.entity_id = entity_id
        self.state = state
        self.attributes = attributes or {}

    @property
    def domain(self):
        return self.entity_id.split(".")[0]

    @property
    def name(self):
        return self.attributes.get("friendly_name") or self.entity_id.split(".")[1].replace("_", " ")


class Event:
    def __init__(self, data):
        self.data = data


class _States(dict):
    def set(self, entity_id, state, attributes=None):
        self[entity_id] = State(entity_id, state, attributes)


class _Services:
    def __init__(self):
        self.calls = []

    async def async_call(self, domain, service, data, blocking=False):
        self.calls.append((domain, service, data))


class _Bus:
    def __init__(self):
        self.events = []

    def async_fire(self, event_type, data):
        self.events.append((event_type, data))


class _Config:
    def __init__(self):
        self.language = "fr"

    def path(self, *parts):
        return "/tmp/cyd-test/" + "/".join(parts)


class _ConfigEntries:
    def __init__(self):
        self.updates = []

    def async_update_entry(self, entry, *, options=None, **kw):
        if options is not None:
            entry.options = options
        self.updates.append(entry)
        return True


class HomeAssistant:
    def __init__(self):
        self.config_entries = _ConfigEntries()
        self.states = _States()
        self.services = _Services()
        self.bus = _Bus()
        self.config = _Config()
        self.data = {}
        self.translations = {}

    async def async_add_executor_job(self, func, *args):
        return func(*args)

    def async_create_task(self, coro, name=None):
        return asyncio.ensure_future(coro)

    def async_create_background_task(self, coro, name=None):
        return asyncio.ensure_future(coro)
