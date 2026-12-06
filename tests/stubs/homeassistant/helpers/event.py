"""Event helpers: the tests trigger the callbacks themselves."""
TRACKED: dict = {}
LATER: list = []


def async_track_state_change_event(hass, entity_ids, action):
    TRACKED["state"] = (list(entity_ids), action)
    return lambda: TRACKED.pop("state", None)


def async_track_time_change(hass, action, **kw):
    TRACKED["time"] = action
    return lambda: TRACKED.pop("time", None)


def async_call_later(hass, delay, action):
    LATER.append(action)
    return lambda: LATER.remove(action) if action in LATER else None
