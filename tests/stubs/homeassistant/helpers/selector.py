"""Selector stubs with the checks Home Assistant makes on their config."""


class _Cfg(dict):
    def __init__(self, **kw):
        for k, v in kw.items():
            if v is None:
                raise ValueError(f"{k}=None is refused by Home Assistant")
        super().__init__(**kw)


SelectSelectorConfig = EntitySelectorConfig = NumberSelectorConfig = _Cfg


class SelectSelectorMode:
    LIST = "list"
    DROPDOWN = "dropdown"


class NumberSelectorMode:
    BOX = "box"
    SLIDER = "slider"


def SelectOptionDict(value, label):
    return {"value": value, "label": label}


class _Sel:
    def __init__(self, config=None):
        self.config = config


class SelectSelector(_Sel):
    def __init__(self, config=None):
        super().__init__(config)
        for o in config.get("options", []):
            ok = isinstance(o, str) or (isinstance(o, dict) and isinstance(o.get("value"), str) and isinstance(o.get("label"), str))
            if not ok:
                raise ValueError(f"invalid option {o!r}")


EntitySelector = NumberSelector = BooleanSelector = TextSelector = IconSelector = _Sel
