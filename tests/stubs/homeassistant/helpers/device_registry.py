class DeviceInfo(dict):
    pass


class _Device:
    def __init__(self, id, identifiers, **kw):
        self.id = id
        self.identifiers = identifiers
        self.__dict__.update(kw)


class _Registry:
    def __init__(self):
        self.devices = {}

    def async_get_or_create(self, config_entry_id, identifiers, **kw):
        key = frozenset(identifiers)
        self.devices.setdefault(key, _Device(f"dev{len(self.devices)}", identifiers, config_entry_id=config_entry_id, **kw))
        return self.devices[key]

    def async_get_device(self, identifiers):
        return self.devices.get(frozenset(identifiers))

    def async_update_device(self, device_id, **kw):
        for d in self.devices.values():
            if d.id == device_id:
                d.__dict__.update(kw)


def async_entries_for_config_entry(registry, config_entry_id):
    return [d for d in registry.devices.values() if getattr(d, "config_entry_id", None) == config_entry_id]


def async_get(hass):
    return hass.data.setdefault("_device_registry", _Registry())
