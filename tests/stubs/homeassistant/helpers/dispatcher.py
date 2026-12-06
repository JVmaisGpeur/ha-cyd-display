_TARGETS: dict = {}
SENT: list = []


def async_dispatcher_send(hass, signal, *args):
    SENT.append(signal)
    for target in list(_TARGETS.get(signal, [])):
        target(*args)


def async_dispatcher_connect(hass, signal, target):
    _TARGETS.setdefault(signal, []).append(target)
    return lambda: _TARGETS[signal].remove(target)
