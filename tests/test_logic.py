"""Logic of the integration: layout, values, formatting, touches.

Runs without Home Assistant (stubs). Fictional values only.
Usage: python tests/test_logic.py
"""
from __future__ import annotations

import asyncio

from common import DEVICE_ID, OPTIONS, check, make_display, make_hass
from homeassistant.helpers import event as EV

from cyd_display.const import ICON_NAV, ICON_TILE


async def push_scenario():
    hass, entry, d = make_display()
    d._subscribe()
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.0.0", "model": "ESP32-2432S028R"})
    return hass, entry, d


async def test_push():
    hass, entry, d = await push_scenario()
    sent = d.client.sent
    kinds = [m["t"] for m in sent]
    check(kinds[0] == "cfg", "connexion : les réglages partent en premier")
    check(kinds.index("layout") > max(i for i, k in enumerate(kinds) if k == "icon"), "les icônes partent avant la mise en page")
    check(kinds[-1] == "hdr" and kinds.count("upd") == 2, "puis les valeurs des 2 pages et l'en-tête")
    cfg = sent[0]
    check(cfg == {"t": "cfg", "inv": False, "rot": False, "abl": False, "slp": 0, "hnd": False, "hth": 20, "lang": "fr"},
          "réglages par défaut envoyés")

    layout = d.client.of("layout")[0]
    pages = layout["pages"]
    check([p["type"] for p in pages] == ["energy", "tiles"], "page Énergie puis page de tuiles")
    check(pages[0]["title"] == "Énergie" and pages[0]["gauge_label"] == "Batterie", "textes de l'écran en français")
    check([c["label"] for c in pages[0]["cards"]] == ["Solaire", "Maison", "Réseau"], "trois cartes Énergie")
    check(pages[1]["nav"] == f"mdi:lightbulb-group@{ICON_NAV}", "icône de navigation choisie par l'utilisateur")
    tiles = pages[1]["tiles"]
    check([t["name"] for t in tiles] == ["Salon", "Cuisine", "Chauffe-eau", "Clim"], "noms : entité, ou nom choisi")
    check(tiles[0]["icon"] == f"mdi:lightbulb@{ICON_TILE}" and tiles[2]["icon"] == f"mdi:water-boiler@{ICON_TILE}",
          "icônes : par type d'entité, ou choisie")
    check(tiles[0]["color"] == "#ffc107" and tiles[2]["color"] == "#ff6f22", "couleurs : ambre pour une lumière, couleur choisie sinon")
    icon_keys = {m["k"] for m in d.client.of("icon")}
    used = {p["nav"] for p in pages} | {t["icon"] for t in tiles} | {c["icon"] for c in pages[0]["cards"]}
    check(used <= icon_keys, "toute icône utilisée a été envoyée")
    check(len(icon_keys) == len(d.client.of("icon")), "chaque icône n'est envoyée qu'une fois")

    energy = d.client.of("upd")[0]
    check(energy["gauge"] == {"pct": 78, "text": "78 %", "sub": "+ 620 W", "color": "#4caf50"}, "jauge : 78 %, en charge, verte")
    check(energy["cards"] == ["2,4 kW", "850 W", "0 W"], "kW avec une virgule, W entiers")

    tvals = {t["i"]: t for t in d.client.of("upd")[1]["tiles"]}
    check(tvals[0] == {"i": 0, "on": True, "state": "Allumé · 80 %"}, "lumière allumée à 80 %")
    check(tvals[1]["on"] is False and tvals[1]["state"] == "Éteint", "lumière éteinte")
    check(tvals[2]["on"] is True and tvals[2]["state"] == "Activé", "interrupteur activé")
    check(tvals[3]["on"] is False and tvals[3]["state"] == "Arrêt · 20,5 °", "clim à l'arrêt avec la température")
    check(d.client.of("hdr")[0]["r"] == "09:58 · 4,2 °C", "en-tête : heure et capteur choisi")

    dev = hass.data["_device_registry"]
    check(dev is not None, "registre des appareils présent")


async def test_device_registry_from_hello():
    from homeassistant.helpers import device_registry as dr
    hass, entry, d = make_display()
    reg = dr.async_get(hass)
    other = reg.async_get_or_create(config_entry_id="autre", identifiers={("cyd_display", "autre-ecran")})
    mine = reg.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("cyd_display", DEVICE_ID)})
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "9.9.9", "model": "ESP32-2432S028 (2 USB)"})
    check(mine.sw_version == "9.9.9" and mine.model == "ESP32-2432S028 (2 USB)", "hello : version et modèle mis à jour")
    check(not hasattr(other, "sw_version"), "hello : l'appareil d'une autre entrée n'est pas touché")


async def test_energy_cases():
    hass, entry, d = make_display()
    s = hass.states
    cfg = OPTIONS["energy"]
    s.set("sensor.batterie_puissance", "-1500", {"unit_of_measurement": "W"})
    s.set("sensor.batterie_niveau", "15", {"unit_of_measurement": "%"})
    v = d._energy_values(0, cfg)
    check(v["gauge"]["sub"] == "− 1,5 kW" and v["gauge"]["color"] == "#f44336", "décharge 1,5 kW, batterie basse en rouge")
    s.set("sensor.batterie_niveau", "35", {"unit_of_measurement": "%"})
    s.set("sensor.batterie_puissance", "3", {"unit_of_measurement": "W"})
    v = d._energy_values(0, cfg)
    check(v["gauge"]["sub"] == "Repos" and v["gauge"]["color"] == "#ff9800", "moins de 5 W : repos ; 35 % en orange")
    v = d._energy_values(0, {**cfg, "battery_invert": True, "grid_invert": True})
    check(v["gauge"]["sub"] == "Repos", "inversion sans effet au repos")
    s.set("sensor.batterie_puissance", "200", {"unit_of_measurement": "W"})
    s.set("sensor.reseau_puissance", "-300", {"unit_of_measurement": "W"})
    v = d._energy_values(0, {**cfg, "battery_invert": True, "grid_invert": True})
    check(v["gauge"]["sub"] == "− 200 W" and v["cards"][2] == "300 W", "signes inversés au choix")
    s.set("sensor.solaire_puissance", "unavailable")
    s.set("sensor.batterie_niveau", "unknown")
    v = d._energy_values(0, cfg)
    check(v["cards"][0] == "—" and v["gauge"]["text"] == "—" and v["gauge"]["color"] == "#9e9e9e", "capteur indisponible : tiret, jauge grise")
    s.set("sensor.solaire_puissance", "0.0012", {"unit_of_measurement": "MW"})
    check(d._energy_values(0, cfg)["cards"][0] == "1,2 kW", "conversion depuis les MW")
    hass.config.language = "en"
    check(d._energy_values(0, cfg)["cards"][0] == "1.2 kW", "en anglais : point décimal")


async def test_energy_flow():
    hass, entry, d = make_display()
    s = hass.states
    cfg = {**OPTIONS["energy"], "style": "flow"}
    check("flow" not in d._energy_values(0, OPTIONS["energy"]), "style Cartes : pas de valeurs d'animation")
    s.set("sensor.solaire_puissance", "2.4", {"unit_of_measurement": "kW"})
    s.set("sensor.reseau_puissance", "-300", {"unit_of_measurement": "W"})
    s.set("sensor.batterie_puissance", "-1500", {"unit_of_measurement": "W"})
    v = d._energy_values(0, cfg)
    check(v["flow"] == {"s": 2400, "g": -300, "b": -1500}, "flux : solaire, injection réseau, décharge batterie (W)")
    v = d._energy_values(0, {**cfg, "grid_invert": True, "battery_invert": True})
    check(v["flow"] == {"s": 2400, "g": 300, "b": 1500}, "flux : signes inversés au choix")
    s.set("sensor.solaire_puissance", "unavailable")
    check(d._energy_values(0, cfg)["flow"]["s"] == 0, "capteur indisponible : pas d'animation")
    await d._async_push_all()
    layout = d.client.of("layout")[-1]["pages"][0]
    check(layout["style"] == "cards" and layout["battery"] is True, "mise en page : style et présence de la batterie")


async def test_partial_energy():
    _, _, d = make_display(options={"energy": {"enabled": True, "solar_power": "sensor.solaire_puissance"}})
    check([p["type"] for p in d.pages] == ["energy"], "page Énergie avec un seul capteur")
    await d._async_push_all()
    cards = d.client.of("layout")[0]["pages"][0]["cards"]
    check([c["label"] for c in cards] == ["Solaire", "", ""], "cartes sans capteur masquées")
    _, _, d = make_display(options={"energy": {"enabled": False, "solar_power": "sensor.x"}})
    check(d.pages == [], "page Énergie désactivée")
    _, _, d = make_display(options={"energy": {"enabled": True}})
    check(d.pages == [], "page Énergie sans capteur : pas de page")


async def test_empty():
    _, _, d = make_display(options={})
    await d._async_push_all()
    layout = d.client.of("layout")[0]
    check(layout["pages"] == [] and "Configurer" in layout["empty_text"], "sans page : message qui explique où configurer")


async def test_press():
    hass, entry, d = await push_scenario()
    await d._async_on_message({"t": "press", "p": 1, "i": 0})
    check(hass.services.calls[-1] == ("homeassistant", "toggle", {"entity_id": "light.salon"}), "appui sur une lumière : bascule")
    check(hass.bus.events[-1] == ("cyd_display_tile_pressed",
                                  {"device_id": DEVICE_ID, "page": 1, "tile": 0, "entity_id": "light.salon"}),
          "événement cyd_display_tile_pressed")
    n = len(hass.services.calls)
    for bad in ({"t": "press", "p": 0, "i": 0}, {"t": "press", "p": 1, "i": 7}, {"t": "press", "p": 9, "i": 0}, {"t": "press"}):
        await d._async_on_message(bad)
    check(len(hass.services.calls) == n, "appuis hors tuile (page Énergie, index faux) ignorés")

    opts = {"pages": [{"title": "T", "tiles": [
        {"entity_id": "scene.soiree"}, {"entity_id": "button.sonnette"},
        {"entity_id": "lock.portail"}, {"entity_id": "sensor.temperature_exterieure"}]}]}
    hass.states.set("lock.portail", "locked")
    _, _, d2 = make_display(hass, opts)
    for i in range(4):
        await d2._async_press(0, i)
    calls = hass.services.calls[n:]
    check(calls == [("scene", "turn_on", {"entity_id": "scene.soiree"}),
                    ("button", "press", {"entity_id": "button.sonnette"}),
                    ("lock", "unlock", {"entity_id": "lock.portail"})],
          "scène lancée, bouton appuyé, serrure déverrouillée, capteur en affichage seul")


async def test_live_updates():
    hass, entry, d = await push_scenario()
    d.client.sent.clear()
    entity_ids, action = EV.TRACKED["state"]
    check(set(entity_ids) >= {"light.salon", "sensor.batterie_niveau", "sensor.temperature_exterieure"},
          "suivi des entités des pages et de l'en-tête")
    hass.states.set("light.salon", "off", {"friendly_name": "Salon", "icon": "mdi:ceiling-light"})
    action(None)
    action(None)
    check(len(EV.LATER) == 1, "plusieurs changements rapprochés : un seul envoi groupé")
    await EV.LATER.pop()(None)
    tiles = {t["i"]: t for t in d.client.of("upd")[1]["tiles"]}
    check(tiles[0]["on"] is False and tiles[0]["state"] == "Éteint", "état mis à jour")
    check(tiles[0].get("k") == f"mdi:ceiling-light@{ICON_TILE}" and any(m["k"] == tiles[0]["k"] for m in d.client.of("icon")),
          "icône de l'entité changée : envoyée puis appliquée")
    d.client.sent.clear()
    EV.TRACKED["time"](None)
    await asyncio.sleep(0)
    check(d.client.of("hdr"), "l'heure est rafraîchie chaque minute")


async def test_options_updated():
    hass, entry, d = await push_scenario()
    entry.options = {**OPTIONS, "display": {"show_clock": False, "rotate_180": True, "sleep_minutes": 5, "header_entity": "sensor.temperature_exterieure"}}
    d.client.sent.clear()
    await d.async_options_updated()
    check(d.client.of("cfg")[0]["rot"] is True and d.client.of("cfg")[0]["slp"] == 5, "nouveaux réglages envoyés sans reconnexion")
    check(d.client.of("hdr")[-1]["r"] == "4,2 °C", "heure masquée sur demande")
    check(d.page_titles == ["Énergie", "Lumières et appareils"], "titres des pages pour la sélection")


async def test_disconnected():
    hass, entry, d = make_display()
    d.client.connected = False
    await d._async_push_all()
    check(d.client.sent == [], "écran déconnecté : rien n'est envoyé")


async def test_brightness_entities():
    from cyd_display.number import CydBrightness
    from cyd_display.switch import CydOptionSwitch
    hass, entry, d = make_display(options={"display": {"auto_brightness": False, "show_clock": True}})
    sw = CydOptionSwitch(d, "auto_brightness")
    sw.hass = hass
    check(sw.is_on is False, "luminosité auto : état lu dans les options")
    await sw.async_turn_on()
    check(entry.options["display"] == {"auto_brightness": True, "show_clock": True}, "luminosité auto activée, autres réglages gardés")
    check(sw.is_on is True and hass.config_entries.updates == [entry], "luminosité auto : options enregistrées")
    num = CydBrightness(d, "brightness")
    d.device_state = {"bl": 60}
    check(num.native_value == 60, "curseur : luminosité actuelle")
    await num.async_set_native_value(35)
    check(d.client.sent[-1] == {"t": "bl", "on": True, "v": 35}, "curseur : luminosité envoyée à l'écran")
    from cyd_display.number import CydSleepDelay
    slp = CydSleepDelay(d, "sleep_minutes")
    check(slp.native_value == 0, "veille : 0 = jamais par défaut")
    await slp.async_set_native_value(10)
    check(entry.options["display"]["sleep_minutes"] == 10 and slp.native_value == 10, "veille : délai enregistré dans les options")
    check(entry.options["display"]["auto_brightness"] is True, "veille : autres réglages gardés")


async def test_wake_on_hand():
    from cyd_display.number import CydHandThreshold
    from cyd_display.switch import CydOptionSwitch
    hass, entry, d = make_display()
    hand = CydOptionSwitch(d, "wake_on_hand")
    hand.hass = hass
    th = CydHandThreshold(d, "hand_threshold")
    th.hass = hass
    check(hand.is_on is False and th.native_value == 20, "réveil à l'approche : désactivé, seuil 20 par défaut")
    await hand.async_turn_on()
    await d.async_options_updated()
    await th.async_set_native_value(45)
    await d.async_options_updated()
    cfg = d.client.of("cfg")[-1]
    check(cfg["hnd"] is True and cfg["hth"] == 45, "réveil à l'approche et seuil envoyés à l'écran (cfg)")
    check(not d.client.of("layout"), "réglage changé : pas de nouvelle mise en page")
    await d._async_on_message({"t": "set", "hnd": False})
    check(entry.options["display"]["wake_on_hand"] is False and entry.options["display"]["hand_threshold"] == 45,
          "écran → HA : réveil à l'approche désactivé depuis la page Réglages")
    await d._async_on_message({"t": "hello", "id": DEVICE_ID})
    labels = d.client.of("layout")[-1]["pages"]
    check(all("labels" not in p or {"hnd", "info", "version", "ip"} <= set(p["labels"]) for p in labels), "textes de la page Réglages")


async def test_header_translated_state():
    from homeassistant.helpers import entity_registry as er
    hass = make_hass()
    hass.states.set("sensor.tarif_periode", "hc", {"friendly_name": "Période tarifaire"})
    er.async_get(hass).entries["sensor.tarif_periode"] = er._Entry(platform="tarifs", translation_key="periode")
    hass.translations["component.tarifs.entity.sensor.periode.state.hc"] = "Heures creuses"
    hass.translations["component.tarifs.entity.sensor.periode.state.dynamique"] = "Prix dynamique"
    _, entry, d = make_display(hass, {"display": {"show_clock": False, "header_entity": "sensor.tarif_periode"}})
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.0.1", "model": "ESP32-2432S028R"})
    check(d.client.of("hdr")[-1]["r"] == "HC", "en-tête : code court en majuscules (hc → HC)")
    hass.states.set("sensor.tarif_periode", "we_hc", {})
    check(d._header_text() == "WE HC", "en-tête : we_hc → WE HC")
    hass.states.set("sensor.tarif_periode", "dynamique", {})
    check(d._header_text() == "Prix dynamique", "en-tête : état plus long traduit")
    hass.states.set("sensor.tarif_periode", "inconnu_xyz", {})
    check(d._header_text() == "inconnu_xyz", "en-tête : état sans traduction affiché tel quel")


async def test_tempo_dots():
    hass = make_hass()
    hass.states.set("sensor.tempo_jour", "Bleu", {})
    hass.states.set("sensor.tempo_demain", "unknown", {})
    _, entry, d = make_display(hass, {"display": {"show_clock": False, "header_entity": "sensor.temperature_exterieure",
                                                  "tempo_today": "sensor.tempo_jour", "tempo_tomorrow": "sensor.tempo_demain"}})
    check(d._header_text() == "4,2 °C · #2196f3 ●# #555555 ●#", "Tempo : pastille bleue, demain inconnu en gris")
    hass.states.set("sensor.tempo_demain", "RED", {})
    check(d._header_text().endswith("#f44336 ●#"), "Tempo : rouge (anglais, majuscules)")
    check({"sensor.tempo_jour", "sensor.tempo_demain"} <= d._watched_entities(), "Tempo : capteurs suivis")


class _Resp:
    def __init__(self, status=200, json=None, body=b"", text=""):
        self.status, self._json, self._body, self._text = status, json, body, text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self):
        return self._json

    async def read(self):
        return self._body

    async def text(self):
        return self._text


class _Session:
    """Fake GitHub + fake screen web page."""

    def __init__(self):
        self.posts = []
        self.release = {"tag_name": "v1.1.0", "body": "Notes", "html_url": "https://example.invalid/r",
                        "assets": [{"name": f"cyd-display-{e}-update.bin", "browser_download_url": f"https://example.invalid/{e}.bin"}
                                   for e in ("cyd", "cyd_2usb")]}

    def get(self, url, **kw):
        if url.endswith("/releases/latest"):
            return _Resp(json=self.release)
        return _Resp(body=url.encode() * 20000)

    def post(self, url, data=None, **kw):
        self.posts.append((url, data.fields[0][2], len(data.fields[0][1])))
        return _Resp(text="OK, restart...")


async def test_firmware_update():
    from cyd_display.firmware import firmware_env, version_tuple
    from cyd_display.update import CydFirmwareUpdate
    check(firmware_env({"env": "cyd_2usb"}) == "cyd_2usb" and firmware_env({"model": "ESP32-2432S028 (2 USB)"}) == "cyd_2usb"
          and firmware_env({"model": "ESP32-2432S028R"}) == "cyd" and firmware_env({}) is None,
          "variante de la carte : champ env, sinon d'après le modèle (firmware 1.0.x)")
    check(version_tuple("v1.10.0") > version_tuple("1.9.3") and version_tuple("dev") is None, "comparaison des versions")
    hass, _, d = make_display()
    hass.session = _Session()
    u = CydFirmwareUpdate(d, "firmware")
    u.hass = hass
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.0.1", "model": "ESP32-2432S028 (2 USB)"})
    await u.async_update()
    check(u.installed_version == "1.0.1" and u.latest_version == "1.1.0" and u.version_is_newer("1.1.0", "1.0.1"),
          "mise à jour : 1.1.0 proposée à la place de 1.0.1")
    check(await u.async_release_notes() == "Notes" and u.release_url == "https://example.invalid/r", "notes de version")
    await u.async_install(None, False)
    check(hass.session.posts == [("http://192.0.2.10/update", "cyd_2usb.bin", len("https://example.invalid/cyd_2usb.bin") * 20000)],
          "installation : fichier de la variante 2 USB envoyé à la page de mise à jour de l'écran")
    check(u.in_progress is False, "installation terminée : plus en cours")
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.1.0", "env": "cyd_2usb"})
    check(not u.version_is_newer(u.latest_version, u.installed_version), "après redémarrage : à jour")
    hass.session.release = {**hass.session.release, "assets": []}
    await u.async_update()
    check(u.latest_version == u.installed_version, "release sans fichier pour la carte : rien à installer")


async def test_settings_page():
    from cyd_display.const import MAX_PAGES
    many = [{"title": f"P{i}", "tiles": [{"entity_id": "light.salon"}]} for i in range(MAX_PAGES)]
    _, entry, d = make_display(options={"pages": many, "display": {"settings_page": True, "sleep_minutes": 5}})
    types = [p["type"] for p in d.pages]
    check(len(types) == MAX_PAGES and types[-1] == "settings", "page Réglages : en dernier, prend la place d'une page")
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.0.1", "model": "ESP32-2432S028R"})
    layout = d.client.of("layout")[-1]["pages"][-1]
    check(layout["type"] == "settings" and layout["labels"]["bl"] == "Luminosité" and 0 in layout["steps"], "page Réglages : textes et paliers envoyés")
    d.client.sent.clear()
    await d._async_on_message({"t": "set", "slp": 10})
    check(entry.options["display"]["sleep_minutes"] == 10, "écran → HA : délai de veille enregistré")
    await d.async_options_updated()
    kinds = [m["t"] for m in d.client.sent]
    check(kinds == ["cfg"] and d.client.sent[0]["slp"] == 10, "réglage depuis l'écran : seulement cfg, pas de nouvelle mise en page")
    await d._async_on_message({"t": "set", "abl": True})
    check(entry.options["display"]["auto_brightness"] is True, "écran → HA : luminosité auto enregistrée")


async def main():
    for t in (test_wake_on_hand, test_push, test_energy_cases, test_energy_flow, test_firmware_update, test_partial_energy, test_empty, test_press,
              test_live_updates, test_options_updated, test_disconnected, test_device_registry_from_hello, test_brightness_entities, test_header_translated_state,
              test_tempo_dots, test_settings_page):
        await t()
    print("Tous les tests de logique sont passés.")


if __name__ == "__main__":
    asyncio.run(main())
