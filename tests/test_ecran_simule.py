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
