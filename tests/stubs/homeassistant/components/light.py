from enum import StrEnum

ATTR_BRIGHTNESS = "brightness"
ATTR_RGB_COLOR = "rgb_color"


class ColorMode(StrEnum):
    BRIGHTNESS = "brightness"
    RGB = "rgb"


class LightEntity:
    pass
