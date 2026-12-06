from enum import StrEnum

ATTR_UNIT_OF_MEASUREMENT = "unit_of_measurement"
CONF_HOST = "host"
CONF_PORT = "port"
STATE_UNAVAILABLE = "unavailable"
STATE_UNKNOWN = "unknown"
PERCENTAGE = "%"


class Platform(StrEnum):
    BUTTON = "button"
    LIGHT = "light"
    NUMBER = "number"
    SELECT = "select"
    SENSOR = "sensor"
    SWITCH = "switch"
    UPDATE = "update"


class EntityCategory(StrEnum):
    CONFIG = "config"
    DIAGNOSTIC = "diagnostic"


class UnitOfTime(StrEnum):
    MINUTES = "min"
