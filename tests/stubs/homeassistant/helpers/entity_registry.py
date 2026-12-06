class _Entry:
    def __init__(self, icon=None, original_icon=None):
        self.icon = icon
        self.original_icon = original_icon


class _Registry:
    def __init__(self):
        self.entries = {}

    def async_get(self, entity_id):
        return self.entries.get(entity_id)


def async_get(hass):
    return hass.data.setdefault("_entity_registry", _Registry())
