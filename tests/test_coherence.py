"""Consistency between the integration, its translations and the firmware.

- every field, menu entry, error and entity has a French and English text;
- every message the integration sends is understood by the firmware, and back;
- one version number everywhere;
- the screen fonts contain every character the screen can show.

Usage: python tests/test_coherence.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re

from common import ROOT, check
from test_flow import new_flow, options_flow

from cyd_display import const as C

COMP = ROOT / "custom_components" / "cyd_display"
FW = ROOT / "firmware"


def load(name):
    return json.loads((COMP / name).read_text(encoding="utf-8"))


def tree(d, prefix=""):
    out = set()
    for k, v in d.items():
        out.add(prefix + k)
        if isinstance(v, dict):
            out |= tree(v, prefix + k + ".")
    return out


def schema_keys(form):
    from homeassistant.data_entry_flow import section

    data, sections = set(), {}
    for marker, value in form["schema"].schema.items():
        if isinstance(value, section):
            sections[marker.schema] = {k.schema for k in value.schema.schema}
        else:
            data.add(marker.schema)
    return data, sections


async def test_translations():
    en, fr, strings = load("translations/en.json"), load("translations/fr.json"), load("strings.json")
    check(strings == en, "strings.json identique à translations/en.json")
    check(tree(en) == tree(fr), "français et anglais ont exactement les mêmes clés")

    flow = new_flow()
    data, _ = schema_keys(await flow.async_step_user())
    check(data <= set(en["config"]["step"]["user"]["data"]), "ajout manuel : champs traduits")

    of = options_flow({"pages": [{"title": "A", "tiles": [{"entity_id": "light.x"}]}]})
    menu = await of.async_step_init()
    check(set(menu["menu_options"]) <= set(en["options"]["step"]["init"]["menu_options"]), "menu : entrées traduites")
    for step in ("energy", "display", "edit_page", "remove_page"):
        data, _ = schema_keys(await getattr(of, f"async_step_{step}")())
        check(data <= set(en["options"]["step"][step]["data"]), f"étape {step} : champs traduits")
    data, sections = schema_keys(await of.async_step_add_page())
    tr = en["options"]["step"]["page"]
    check(data <= set(tr["data"]), "page de tuiles : champs traduits")
    check(all(keys <= set(tr["sections"][name]["data"]) for name, keys in sections.items()), "sections des tuiles traduites")
    check(set(C.COLOR_OPTIONS) == set(en["selector"]["color"]["options"]), "toutes les couleurs ont un nom")

    keys = set()
    for f in COMP.glob("*.py"):
        keys |= set(re.findall(r'Cyd\w+\(\s*(?:entry\.runtime_data|display),\s*"(\w+)"\)', f.read_text(encoding="utf-8")))
    ent = {k for platform in en["entity"].values() for k in platform}
    check(keys and keys <= ent, f"entités traduites ({', '.join(sorted(keys))})")
    icons = load("icons.json")["entity"]
    check(all(k in ent for p in icons.values() for k in p), "icons.json ne cite que des entités existantes")


def test_protocol():
    py = "\n".join(f.read_text(encoding="utf-8") for f in COMP.glob("*.py"))
    main = (FW / "src" / "main.cpp").read_text(encoding="utf-8")
    ha_sends = set(re.findall(r'\{\s*"t":\s*"(\w+)"', py))
    fw_handles = set(re.findall(r'strcmp\(t, "(\w+)"\)', main))
    check(ha_sends and ha_sends <= fw_handles, f"le firmware comprend tout ce qu'envoie HA ({', '.join(sorted(ha_sends))})")
    fw_sends = set(re.findall(r'doc\["t"\] = "(\w+)"', main))
    ha_handles = set(re.findall(r'kind == "(\w+)"', py))
    check(fw_sends <= ha_handles, f"HA comprend tout ce qu'envoie l'écran ({', '.join(sorted(fw_sends))})")
    check(f'_cyd-display._tcp.local.' in load("manifest.json")["zeroconf"] and 'MDNS.addService("cyd-display", "tcp"' in main,
          "même service de découverte des deux côtés")
    check(f"DEFAULT_PORT = 81" in (COMP / "const.py").read_text() and "#define WS_PORT 81" in main, "même port des deux côtés")


def test_versions():
    version = load("manifest.json")["version"]
    pio = (FW / "platformio.ini").read_text()
    check(f'FW_VERSION=\\"{version}\\"' in pio, f"firmware en version {version}")
    for m in (FW / "web").glob("manifest-*.json"):
        check(json.loads(m.read_text())["version"] == version, f"{m.name} en version {version}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    check(re.search(r"^## (\S+)", changelog, re.M)[1] == version, "CHANGELOG commence par cette version")


def font_chars(name):
    src = (FW / "src" / "fonts" / f"{name}.c").read_text()
    start = int(re.search(r"\.range_start = (\d+)", src)[1])
    body = src.split("unicode_list_0[] = {")[1].split("};")[0]
    return {chr(start + int(x, 16)) for x in re.findall(r"0x([0-9a-f]+)", body)}


def test_fonts():
    chars = font_chars("roboto_12") & font_chars("roboto_14") & font_chars("roboto_22")
    texts = [t for lang in C.SCREEN_TEXT.values() for t in lang.values()]
    texts += re.findall(r'"((?:[^"\\]|\\.)*)"', (FW / "src" / "main.cpp").read_text(encoding="utf-8").split("handleMessage")[0])
    texts += ["—", "− 1,5 kW", "+ 620 W", "09:58 · 4,2 °C", "78 %", "20,5 °", "…", "€"]
    tr = load("translations/fr.json")["selector"]["color"]["options"]
    texts += list(tr.values())
    missing = {c for t in texts for c in t if c not in chars and c not in "\n\\"}
    check(not missing, "polices de l'écran : tous les caractères affichés existent" + (f" (manque {missing})" if missing else ""))


def test_screen_chars():
    from cyd_display.text import SCREEN_CHARS, screen_message, screen_text
    chars = font_chars("roboto_12") & font_chars("roboto_14") & font_chars("roboto_22")
    check(set(SCREEN_CHARS) == chars, "caractères autorisés = caractères des polices")
    check(screen_text("Œufs aujourd'hui") == "Œufs aujourd'hui", "« Œufs » gardé tel quel")
    check(screen_text("0,25 € ≥ 3 🙂 ĉ") == "0,25 € >= 3  c", "caractères inconnus remplacés ou retirés")
    msg = screen_message({"t": "upd", "tiles": [{"i": 0, "state": "Ā"}], "d": "AA=="})
    check(msg == {"t": "upd", "tiles": [{"i": 0, "state": "A"}], "d": "AA=="}, "message : seuls les textes sont filtrés")


def test_icons():
    mdi_dir = os.environ.get("MDI_DIR")
    names = {C.NAV_ICON_ENERGY, C.NAV_ICON_TILES, *C.CARD_ICONS, *C.DOMAIN_ICONS.values(), "mdi:help-circle-outline"}
    if not mdi_dir:
        print("MDI_DIR non défini : contrôle des noms d'icônes ignoré")
        return
    from cyd_display.mdi import _CODE_RE

    text = (__import__("pathlib").Path(mdi_dir) / "scss" / "_variables.scss").read_text(encoding="utf-8")
    codes = {m[1] for m in _CODE_RE.finditer(text)}
    check(len(codes) > 7000, f"carte des icônes MDI lue ({len(codes)} icônes)")
    unknown = {n for n in names if n[4:] not in codes}
    check(not unknown, "toutes les icônes par défaut existent dans MDI" + (f" (inconnues : {unknown})" if unknown else ""))


async def main():
    await test_translations()
    test_protocol()
    test_versions()
    test_fonts()
    test_screen_chars()
    test_icons()
    print("Tous les contrôles de cohérence sont passés.")


if __name__ == "__main__":
    asyncio.run(main())
