"""Config flow and options flow (pages set up from the Home Assistant UI).

Runs without Home Assistant (stubs). Fictional values only.
Usage: python tests/test_flow.py
"""
from __future__ import annotations

import asyncio

from common import DEVICE_ID, check, make_hass
from homeassistant.config_entries import AbortFlow, ConfigEntry, ConfigFlow
from homeassistant.data_entry_flow import section
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from cyd_display import config_flow as CF
from cyd_display.client import CannotConnect


def new_flow():
    """Home Assistant's flow manager sets hass and context on new flows."""
    flow = CF.CydConfigFlow()
    flow.hass = make_hass()
    flow.context = {}
    flow.unique_id = None
    return flow


def keys(form):
    return [k.schema for k in form["schema"].schema]


async def test_user_flow():
    flow = new_flow()
    form = await flow.async_step_user()
    check(form["type"] == "form" and keys(form) == ["host"], "ajout manuel : une seule question, l'adresse")

    async def fail(*a):
        raise CannotConnect

    async def ok(h, host, port):
        return {"t": "hello", "id": DEVICE_ID, "fw": "1.0.0"}

    CF.async_probe = fail
    res = await flow.async_step_user({"host": " 192.0.2.10 "})
    check(res["errors"] == {"base": "cannot_connect"}, "écran injoignable : message d'erreur")
    CF.async_probe = ok
    res = await flow.async_step_user({"host": " 192.0.2.10 "})
    check(res["type"] == "create_entry" and res["title"] == "CYD Display 000001", "écran ajouté, titre court")
    check(res["data"] == {"host": "192.0.2.10", "port": 81, "device_id": DEVICE_ID}, "adresse nettoyée, identifiant de l'écran gardé")


async def test_zeroconf():
    flow = new_flow()
    info = ZeroconfServiceInfo(host="192.0.2.11", port=81, hostname=f"{DEVICE_ID}.local.", properties={"id": DEVICE_ID})
    form = await flow.async_step_zeroconf(info)
    check(form["step_id"] == "zeroconf_confirm" and flow.context.get("confirm_only"), "découverte : simple confirmation")
    check(flow.context["title_placeholders"]["name"] == "CYD Display 000001", "nom affiché dans « Découverts »")
    res = await flow.async_step_zeroconf_confirm({})
    check(res["type"] == "create_entry" and res["data"]["host"] == "192.0.2.11", "écran découvert ajouté")

    ConfigFlow.configured = {DEVICE_ID: {"host": "192.0.2.11"}}
    try:
        await new_flow().async_step_zeroconf(
            ZeroconfServiceInfo(host="192.0.2.12", port=81, hostname="x.local.", properties={"id": DEVICE_ID}))
        check(False, "abandon attendu")
    except AbortFlow as err:
        check(err.reason == "already_configured" and ConfigFlow.configured[DEVICE_ID]["host"] == "192.0.2.12",
              "écran déjà ajouté : nouvelle adresse IP mise à jour")
    ConfigFlow.configured = {}
    res = await new_flow().async_step_zeroconf(
        ZeroconfServiceInfo(host="fe80::1", port=81, hostname="x.local.", properties={"id": "cyd-display-000002"}))
    check(res == {"type": "abort", "reason": "ipv6_not_supported"}, "adresse IPv6 ignorée")


def options_flow(options=None):
    flow = CF.CydOptionsFlow()
    flow.config_entry = ConfigEntry({"host": "192.0.2.10", "device_id": DEVICE_ID}, options or {})
    flow.hass = make_hass()
    return flow


async def test_options():
    flow = options_flow()
    menu = await flow.async_step_init()
    check(menu["menu_options"] == ["energy", "add_page", "display", "save"], "menu de départ : pas de modification sans page")

    form = await flow.async_step_energy()
    check(keys(form) == ["enabled", "title", "style", "battery_soc", "battery_power", "battery_invert", "solar_power",
                         "home_power", "grid_power", "grid_invert"], "page Énergie : les capteurs et leurs options")
    await flow.async_step_energy({"enabled": True, "solar_power": "sensor.solaire_puissance", "title": "",
                                  "battery_invert": False, "grid_invert": False})
    check(flow.opts["energy"] == {"enabled": True, "solar_power": "sensor.solaire_puissance",
                                  "battery_invert": False, "grid_invert": False}, "champs vides non enregistrés")

    form = await flow.async_step_add_page()
    check(keys(form)[:2] == ["title", "icon"] and keys(form)[2:] == ["tile_1", "tile_2", "tile_3", "tile_4"],
          "page de tuiles : titre, icône, 4 sections")
    sections = [k for k in form["schema"].schema.values() if isinstance(k, section)]
    check(len(sections) == 4 and not sections[0].options["collapsed"] and sections[3].options["collapsed"],
          "tuile 1 dépliée, tuiles vides repliées")
    tile_keys = [k.schema for k in sections[0].schema.schema]
    check(tile_keys == ["entity_id", "name", "icon", "color"], "par tuile : entité, nom, icône, couleur")

    empty = {f"tile_{n}": {"color": "auto"} for n in range(1, 5)}
    res = await flow.async_step_page({"title": "Vide", **empty})
    check(res["errors"] == {"base": "no_tiles"}, "page sans entité refusée")

    page = {"title": " Salon ", "icon": "mdi:sofa", **empty,
            "tile_1": {"entity_id": "light.salon", "color": "auto"},
            "tile_3": {"entity_id": "switch.chauffe_eau", "name": "Chauffe-eau", "color": "deep-orange"}}
    menu = await flow.async_step_page(page)
    check(menu["type"] == "menu" and "edit_page" in menu["menu_options"], "retour au menu, modification possible")
    check(flow.opts["pages"] == [{"title": "Salon", "icon": "mdi:sofa", "tiles": [
        {"entity_id": "light.salon"}, {}, {"entity_id": "switch.chauffe_eau", "name": "Chauffe-eau", "color": "deep-orange"}, {}]}],
        "page enregistrée, couleur « auto » non stockée, emplacements vides gardés")
    check("Salon (2/4)" in menu["placeholders"]["summary"], "résumé des pages dans le menu")

    form = await flow.async_step_edit_page()
    check(form["schema"].schema[next(iter(form["schema"].schema))].config["options"] == [{"value": "0", "label": "Salon"}],
          "choix de la page à modifier")
    form = await flow.async_step_edit_page({"page": "0"})
    sec1 = form["schema"].schema[next(k for k in form["schema"].schema if k.schema == "tile_1")]
    entity_marker = next(k for k in sec1.schema.schema if k.schema == "entity_id")
    check(entity_marker.description == {"suggested_value": "light.salon"}, "modification : valeurs actuelles proposées")
    await flow.async_step_page({**page, "title": "Séjour"})
    check(len(flow.opts["pages"]) == 1 and flow.opts["pages"][0]["title"] == "Séjour", "page modifiée sans doublon")

    await flow.async_step_add_page()
    await flow.async_step_page({"title": "Cuisine", **empty, "tile_1": {"entity_id": "light.cuisine"}})
    await flow.async_step_remove_page({"page": "0"})
    check([p["title"] for p in flow.opts["pages"]] == ["Cuisine"], "page supprimée")

    form = await flow.async_step_display()
    check(keys(form) == ["show_clock", "header_entity", "tempo_today", "tempo_tomorrow", "settings_page",
                         "sleep_minutes", "wake_on_hand", "hand_threshold", "auto_brightness", "invert_colors", "rotate_180"],
          "réglages d'affichage")
    await flow.async_step_display({"show_clock": True, "sleep_minutes": 5.0, "auto_brightness": True,
                                   "invert_colors": False, "rotate_180": False})
    check(flow.opts["display"]["sleep_minutes"] == 5 and isinstance(flow.opts["display"]["sleep_minutes"], int),
          "délai de veille enregistré en minutes entières")
    res = await flow.async_step_save()
    check(res["type"] == "create_entry" and res["data"] is flow.opts, "Enregistrer et fermer : options sauvegardées")
    check(flow.config_entry.options == {}, "l'entrée d'origine n'est pas modifiée avant l'enregistrement")

    full = options_flow({"pages": [{"title": str(i), "tiles": [{"entity_id": "light.x"}]} for i in range(7)]})
    menu = await full.async_step_init()
    check("add_page" not in menu["menu_options"], "8 pages au maximum (Énergie comprise)")


async def main():
    await test_user_flow()
    await test_zeroconf()
    await test_options()
    print("Tous les tests des formulaires sont passés.")


if __name__ == "__main__":
    asyncio.run(main())
