class _Entry:
    def __init__(self, icon=None, original_icon=None, platform=None, translation_key=None):
        self.icon = icon
        self.original_icon = original_icon
        self.platform = platform
        self.translation_key = translation_key


class _Registry:
    def __init__(self):
        self.entries = {}

    def async_get(self, entity_id):
        return self.entries.get(entity_id)


def async_get(hass):
    return hass.data.setdefault("_entity_registry", _Registry())
