class Entity:
    hass = None
    _attr_translation_key = None
    _attr_unique_id = None

    def async_on_remove(self, func):
        pass

    def async_write_ha_state(self):
        self.written = getattr(self, "written", 0) + 1
