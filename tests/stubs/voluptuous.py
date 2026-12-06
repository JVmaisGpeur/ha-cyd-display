"""Minimal voluptuous stub (only what the flows use)."""
UNDEFINED = object()


class _Marker:
    def __init__(self, key, default=UNDEFINED, description=None):
        self.schema = key
        self.default = default
        self.description = description

    def __hash__(self):
        return hash(self.schema)

    def __eq__(self, o):
        return getattr(o, "schema", o) == self.schema


class Required(_Marker):
    pass


class Optional(_Marker):
    pass


class Schema:
    def __init__(self, schema):
        self.schema = schema

    def keys(self):
        return [k.schema for k in self.schema]
