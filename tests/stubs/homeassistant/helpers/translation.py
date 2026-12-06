async def async_get_translations(hass, language, category, integrations=None):
    return dict(hass.translations)
