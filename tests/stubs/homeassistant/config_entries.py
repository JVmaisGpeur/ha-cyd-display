ConfigFlowResult = dict


class ConfigEntry:
    def __init__(self, data, options=None, entry_id="e1", title="CYD Display 000001"):
        self.data = data
        self.options = options or {}
        self.entry_id = entry_id
        self.title = title
        self.runtime_data = None

    def __class_getitem__(cls, item):
        return cls


class AbortFlow(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class _Flow:
    def async_show_form(self, step_id, data_schema=None, errors=None, description_placeholders=None):
        return {"type": "form", "step_id": step_id, "schema": data_schema, "errors": errors or {},
                "placeholders": description_placeholders}

    def async_show_menu(self, step_id, menu_options, description_placeholders=None):
        return {"type": "menu", "step_id": step_id, "menu_options": menu_options,
                "placeholders": description_placeholders}

    def async_create_entry(self, title="", data=None, options=None):
        return {"type": "create_entry", "title": title, "data": data}

    def async_abort(self, reason):
        return {"type": "abort", "reason": reason}


class ConfigFlow(_Flow):
    configured: dict = {}

    def __init_subclass__(cls, domain=None, **kw):
        super().__init_subclass__(**kw)

    async def async_set_unique_id(self, uid, *, raise_on_progress=True):
        self.unique_id = uid

    def _abort_if_unique_id_configured(self, updates=None):
        if self.unique_id in ConfigFlow.configured:
            ConfigFlow.configured[self.unique_id].update(updates or {})
            raise AbortFlow("already_configured")

    def _set_confirm_only(self):
        self.context["confirm_only"] = True


class OptionsFlow(_Flow):
    config_entry: ConfigEntry
