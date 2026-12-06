"""End-to-end test on a simulated screen.

The real firmware UI (firmware/src/ui.cpp + LVGL 8.3) is compiled for the PC
(tools/simulator). The messages produced by the integration are fed to it,
taps are simulated, and screenshots are saved in tests/output/.

Needs the simulator binary in CYD_SIM (see tools/simulator/build.sh).
MDI_DIR (copy of MaterialDesign-Webfont) gives real icons in the screenshots.
Usage: CYD_SIM=/path/cyd_sim python tests/test_ecran_simule.py
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import subprocess
import sys

from common import DEVICE_ID, HERE, check, make_display

OUT = HERE / "output"

# Screen coordinates (320 x 240): header 24 px, content, bottom bar 34 px.
NAV_Y = 223
TILE_CENTERS = [(82, 69), (238, 69), (82, 159), (238, 159)]


def run_screen(messages: list[dict]) -> list[dict]:
    sim = os.environ.get("CYD_SIM")
    stdin = "\n".join(json.dumps(m, ensure_ascii=False) for m in messages) + "\n"
    res = subprocess.run([sim], input=stdin.encode(), capture_output=True, timeout=120, cwd=OUT)
    if res.returncode != 0:
        raise AssertionError(f"simulateur en échec ({res.returncode}) : {res.stderr.decode()}")
    return [json.loads(line) for line in res.stdout.decode().splitlines() if line.strip()]


def to_png(name: str):
    ppm = OUT / f"{name}.ppm"
    try:
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(ppm).convert("RGB")
    img.save(OUT / f"{name}.png")
    ppm.unlink()
    return img


def near(px, rgb, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(px, rgb))


async def scenario():
    hass, entry, d = make_display()
    await d._async_on_message({"t": "hello", "id": DEVICE_ID, "fw": "1.0.0"})
    msgs = list(d.client.sent)
    msgs += [
        {"t": "snap", "file": "page_energie.ppm"},
        {"t": "click", "x": 240, "y": NAV_Y},
        {"t": "snap", "file": "page_tuiles.ppm"},
        {"t": "click", "x": TILE_CENTERS[0][0], "y": TILE_CENTERS[0][1]},
        {"t": "click", "x": TILE_CENTERS[2][0], "y": TILE_CENTERS[2][1]},
    ]
    out = run_screen(msgs)
    check(out[-1] == {"t": "done", "pages": 2, "current": 1}, "l'écran a construit 2 pages et affiche la page de tuiles")
    check({"t": "page", "p": 1} in out, "appui sur la barre du bas : changement de page signalé")
    presses = [m for m in out if m["t"] == "press"]
    check(presses == [{"t": "press", "p": 1, "i": 0}, {"t": "press", "p": 1, "i": 2}], "appuis sur les tuiles 1 et 3 remontés")

    for p in presses:
        await d._async_on_message(p)
    check(hass.services.calls[-2:] == [("homeassistant", "toggle", {"entity_id": "light.salon"}),
                                       ("homeassistant", "toggle", {"entity_id": "switch.chauffe_eau"})],
          "Home Assistant bascule les bonnes entités")

    energy = to_png("page_energie")
    tiles = to_png("page_tuiles")
    if energy is not None:
        check(near(energy.getpixel((5, 100)), (0x11, 0x11, 0x11), 8), "fond sombre de Home Assistant")
        greens = sum(1 for x in range(20, 130) for y in range(30, 140) if near(energy.getpixel((x, y)), (0x4c, 0xaf, 0x50), 30))
        check(greens > 300, "jauge de batterie verte dessinée")
        check(near(energy.getpixel((300, 60)), (0x1c, 0x1c, 0x1c), 8), "carte Solaire dessinée")
        amber = sum(1 for x in range(18, 52) for y in range(50, 90) if near(tiles.getpixel((x, y)), (0xff, 0xc1, 0x07), 40))
        check(amber > 30, "icône de la lumière allumée en ambre")
        grey_tile = tiles.getpixel((174 + 17, 52 + 2))
        check(near(grey_tile, (0x2a, 0x2a, 0x2a), 10), "tuile éteinte : pastille grise")

    # Empty configuration: explanation screen
    _, _, d2 = make_display(options={})
    await d2._async_push_all()
    out = run_screen(d2.client.sent + [{"t": "snap", "file": "ecran_vide.ppm"}])
    check(out[-1]["pages"] == 0, "sans page : écran d'explication")
    to_png("ecran_vide")

    # English and a full page of 4 tiles after a live update
    hass3, _, d3 = make_display()
    hass3.config.language = "en"
    hass3.translations = {"component.light.entity_component._.state.on": "On",
                          "component.light.entity_component._.state.off": "Off"}
    await d3._async_on_message({"t": "hello", "id": DEVICE_ID})
    out = run_screen(d3.client.sent + [{"t": "snap", "file": "page_energie_en.ppm"}])
    check(out[-1]["pages"] == 2, "interface en anglais affichée")
    to_png("page_energie_en")

    # Settings page, « Œ » in a tile name, Tempo dots and HC in the header
    import copy
    from common import OPTIONS
    opts = copy.deepcopy(OPTIONS)
    opts["pages"][0]["tiles"][3] = {"entity_id": "light.cuisine", "name": "Œufs aujourd'hui"}
    opts["display"] = {"header_entity": "sensor.tarif_periode", "tempo_today": "sensor.tempo_jour",
                       "tempo_tomorrow": "sensor.tempo_demain", "settings_page": True,
                       "sleep_minutes": 5, "auto_brightness": False, "show_clock": False}
    hass4, entry4, d4 = make_display(options=opts)
    hass4.states.set("sensor.tarif_periode", "hc", {})
    hass4.states.set("sensor.tempo_jour", "bleu", {})
    hass4.states.set("sensor.tempo_demain", "rouge", {})
    await d4._async_on_message({"t": "hello", "id": DEVICE_ID})
    hdr = [m for m in d4.client.sent if m["t"] == "hdr"][-1]["r"]
    check(hdr == "HC · #2196f3 ●# #f44336 ●#", "en-tête : HC et deux pastilles Tempo")
    settings_x = 320 * 5 // 6  # 3rd of 3 buttons in the bottom bar
    out = run_screen(d4.client.sent + [
        {"t": "click", "x": 160, "y": NAV_Y},
        {"t": "snap", "file": "page_tuiles_oe.ppm"},
        {"t": "click", "x": settings_x, "y": NAV_Y},
        {"t": "snap", "file": "page_reglages.ppm"},
        {"t": "click", "x": 284, "y": 176},  # + : 5 → 10 min
        {"t": "click", "x": 178, "y": 176},  # − : 10 → 5 min
        {"t": "click", "x": 285, "y": 119},  # automatic brightness on
        {"t": "snap", "file": "page_reglages_apres.ppm"},
    ])
    check(out[-1] == {"t": "done", "pages": 3, "current": 2}, "page Réglages construite et affichée")
    sets = [m for m in out if m["t"] == "set"]
    check(sets == [{"t": "set", "slp": 10}, {"t": "set", "slp": 5}, {"t": "set", "abl": 1}],
          "réglages de l'écran remontés (veille +/−, luminosité auto)" + f" {sets}")
    for m in sets:
        await d4._async_on_message(m)
    check(entry4.options["display"]["auto_brightness"] is True and entry4.options["display"]["sleep_minutes"] == 5,
          "réglages de l'écran enregistrés dans Home Assistant")
    tiles_oe = to_png("page_tuiles_oe")
    settings = to_png("page_reglages")
    after = to_png("page_reglages_apres")
    if settings is not None:
        blue = sum(1 for x in range(200, 316) for y in range(2, 20) if near(settings.getpixel((x, y)), (0x21, 0x96, 0xf3), 50))
        red = sum(1 for x in range(200, 316) for y in range(2, 20) if near(settings.getpixel((x, y)), (0xf4, 0x43, 0x36), 50))
        check(blue > 8 and red > 8, f"pastilles Tempo bleue et rouge dans l'en-tête ({blue}, {red})")
        accent = sum(1 for x in range(20, 300) for y in range(56, 76) if near(settings.getpixel((x, y)), (0x03, 0xa9, 0xf4), 40))
        check(accent > 100, "curseur de luminosité dessiné")
        sw_on = sum(1 for x in range(250, 310) for y in range(105, 135) if near(after.getpixel((x, y)), (0x03, 0xa9, 0xf4), 40))
        check(sw_on > 100, "interrupteur luminosité auto activé")
        check(tiles_oe is not None, "capture « Œufs »")

    # Settings page scrolled down: wake on approach switch, Information drop-down
    out = run_screen(d4.client.sent + [
        {"t": "click", "x": settings_x, "y": NAV_Y},
        {"t": "drag", "x": 60, "y": 160, "dy": -140},
        {"t": "snap", "file": "page_reglages_bas.ppm"},
        {"t": "click", "x": 285, "y": 123},  # wake on approach on
        {"t": "click", "x": 120, "y": 175},  # Information: open
        {"t": "wait", "ms": 600},
        {"t": "snap", "file": "page_reglages_infos.ppm"},
    ])
    check([m for m in out if m["t"] == "set"] == [{"t": "set", "hnd": 1}], "page Réglages défilée : réveil à l'approche activé")
    check(out[-1] == {"t": "done", "pages": 3, "current": 2}, "pas de changement de page en faisant défiler")
    bas, infos = to_png("page_reglages_bas"), to_png("page_reglages_infos")
    if bas is not None:
        sw = sum(1 for x in range(250, 310) for y in range(110, 140) if near(bas.getpixel((x, y)), (0x03, 0xa9, 0xf4), 40))
        check(sw < 20, "après défilement : interrupteur réveil à l'approche visible, éteint")
        card = sum(1 for y in range(24, 206) if near(infos.getpixel((20, y)), (0x1c, 0x1c, 0x1c), 6))
        check(card > 90, f"case Informations ouverte ({card} lignes de carte)")

    # Energy page, animated flow style: grid import, battery charging, solar
    opts = copy.deepcopy(OPTIONS)
    opts["energy"]["style"] = "flow"
    hass5, _, d5 = make_display(options=opts)
    hass5.states.set("sensor.reseau_puissance", "300", {"unit_of_measurement": "W"})
    await d5._async_on_message({"t": "hello", "id": DEVICE_ID})
    layout = [m for m in d5.client.sent if m["t"] == "layout"][-1]["pages"][0]
    check(layout["style"] == "flow", "page Énergie en style Flux")
    out = run_screen(d5.client.sent + [
        {"t": "snap", "file": "page_flux.ppm"},
        {"t": "wait", "ms": 450},
        {"t": "snap", "file": "page_flux_2.ppm"},
    ])
    check(out[-1]["pages"] == 2, "vue Flux construite")
    f1, f2 = to_png("page_flux"), to_png("page_flux_2")
    if f1 is not None:
        def count(img, rgb, box, tol=40):
            x0, y0, x1, y1 = box
            return sum(1 for x in range(x0, x1) for y in range(y0, y1) if near(img.getpixel((x, y)), rgb, tol))
        check(count(f1, (0xff, 0xc1, 0x07), (118, 26, 182, 90)) > 60, "nœud Solaire (bordure jaune)")
        check(count(f1, (0x03, 0xa9, 0xf4), (228, 76, 304, 154)) > 80, "nœud Maison (bordure bleue)")
        check(count(f1, (0x4c, 0xaf, 0x50), (118, 140, 182, 204)) > 40, "nœud Batterie (anneau vert 78 %)")
        moved = sum(1 for x in range(60, 240) for y in range(30, 200) if f1.getpixel((x, y)) != f2.getpixel((x, y)))
        check(moved > 20, f"les points avancent sur les lignes ({moved} pixels changés)")


def main():
    if not os.environ.get("CYD_SIM"):
        print("CYD_SIM non défini : test du simulateur ignoré (voir tools/simulator/build.sh).")
        return 0
    OUT.mkdir(exist_ok=True)
    asyncio.run(scenario())
    print(f"Captures d'écran dans {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
