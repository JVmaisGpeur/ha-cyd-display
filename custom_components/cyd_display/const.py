"""Constants for CYD Display."""

from __future__ import annotations

DOMAIN = "cyd_display"

CONF_DEVICE_ID = "device_id"
DEFAULT_PORT = 81

EVENT_TILE_PRESSED = f"{DOMAIN}_tile_pressed"

# Options
OPT_ENERGY = "energy"
OPT_PAGES = "pages"
OPT_DISPLAY = "display"

TILES_PER_PAGE = 4
HAND_THRESHOLD_DEFAULT = 20  # rise of the raw light reading that wakes the screen
MAX_PAGES = 8  # including the energy page

# Icon sizes (pixels) rendered for the screen
ICON_NAV = 20
ICON_CARD = 20
ICON_TILE = 22

# Home Assistant UI colours
COLORS: dict[str, str] = {
    "amber": "#ffc107",
    "yellow": "#ffeb3b",
    "orange": "#ff9800",
    "deep-orange": "#ff6f22",
    "red": "#f44336",
    "pink": "#e91e63",
    "purple": "#926bc7",
    "indigo": "#3f51b5",
    "blue": "#2196f3",
    "light-blue": "#03a9f4",
    "cyan": "#00bcd4",
    "teal": "#009688",
    "green": "#4caf50",
    "light-green": "#8bc34a",
    "grey": "#9e9e9e",
}
COLOR_OPTIONS = ["auto", *COLORS]

DOMAIN_COLORS: dict[str, str] = {
    "light": "amber",
    "switch": "amber",
    "input_boolean": "amber",
    "fan": "cyan",
    "climate": "deep-orange",
    "water_heater": "deep-orange",
    "cover": "purple",
    "lock": "green",
    "media_player": "light-blue",
    "vacuum": "teal",
    "binary_sensor": "amber",
    "sensor": "light-blue",
}

DOMAIN_ICONS: dict[str, str] = {
    "light": "mdi:lightbulb",
    "switch": "mdi:toggle-switch-variant",
    "input_boolean": "mdi:toggle-switch-variant",
    "fan": "mdi:fan",
    "climate": "mdi:thermostat",
    "water_heater": "mdi:water-boiler",
    "cover": "mdi:window-shutter",
    "lock": "mdi:lock",
    "media_player": "mdi:cast",
    "scene": "mdi:palette",
    "script": "mdi:script-text",
    "button": "mdi:gesture-tap-button",
    "input_button": "mdi:gesture-tap-button",
    "automation": "mdi:robot",
    "vacuum": "mdi:robot-vacuum",
    "binary_sensor": "mdi:checkbox-blank-circle-outline",
    "sensor": "mdi:eye",
    "siren": "mdi:bullhorn",
    "humidifier": "mdi:air-humidifier",
}

NAV_ICON_ENERGY = "mdi:lightning-bolt"
NAV_ICON_TILES = "mdi:view-grid"
NAV_ICON_SETTINGS = "mdi:cog"
# Sleep delays offered by the − / + buttons of the on-screen settings page (minutes)
SLEEP_STEPS = (0, 1, 2, 5, 10, 15, 30, 60, 120, 240)
# Tempo day colours shown as dots in the header
TEMPO_COLORS = {"bleu": "#2196f3", "blue": "#2196f3", "blanc": "#ffffff", "white": "#ffffff", "rouge": "#f44336", "red": "#f44336"}
TEMPO_UNKNOWN = "#555555"
CARD_ICONS = ("mdi:solar-power-variant", "mdi:home-lightning-bolt", "mdi:transmission-tower")
CARD_COLORS = ("#ffc107", "#03a9f4", "#9e9e9e")

# Texts drawn on the screen (the HA translation files cover the UI only)
SCREEN_TEXT: dict[str, dict[str, str]] = {
    "fr": {
        "energy": "Énergie",
        "battery": "Batterie",
        "solar": "Solaire",
        "home": "Maison",
        "grid": "Réseau",
        "idle": "Repos",
        "page": "Page",
        "unavailable": "Indisponible",
        "settings": "Réglages",
        "brightness": "Luminosité",
        "auto_brightness": "Luminosité automatique",
        "sleep": "Mise en veille",
        "never": "Jamais",
        "info": "Informations",
        "version": "Version",
        "ip": "Adresse IP",
        "wake_hand": "Réveil à l'approche",
        "empty_title": "Écran prêt",
        "empty_text": (
            "Dans Home Assistant : Paramètres > Appareils et services > "
            "CYD Display > Configurer, puis ajoutez vos pages."
        ),
    },
    "en": {
        "energy": "Energy",
        "battery": "Battery",
        "solar": "Solar",
        "home": "Home",
        "grid": "Grid",
        "idle": "Idle",
        "page": "Page",
        "unavailable": "Unavailable",
        "settings": "Settings",
        "brightness": "Brightness",
        "auto_brightness": "Automatic brightness",
        "sleep": "Sleep after",
        "never": "Never",
        "info": "Information",
        "version": "Version",
        "ip": "IP address",
        "wake_hand": "Wake on approach",
        "empty_title": "Display ready",
        "empty_text": (
            "In Home Assistant: Settings > Devices & services > "
            "CYD Display > Configure, then add your pages."
        ),
    },
}
