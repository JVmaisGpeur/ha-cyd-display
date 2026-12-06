"""Icon rendering (mdi.py): cache, rendering, no Internet.

Usage: MDI_DIR=/path/MaterialDesign-Webfont python tests/test_icones.py
(without MDI_DIR only the offline behaviour is checked)
"""
from __future__ import annotations

import asyncio
import base64
import os
import pathlib
import shutil

from common import check, make_hass

import aiohttp
from cyd_display import mdi


class FailingSession:
    def get(self, *a, **k):
        raise aiohttp.ClientError("no network")


async def test_offline():
    hass = make_hass()
    hass.config.path = lambda *p: "/tmp/cyd-test-offline/" + "/".join(p)
    shutil.rmtree("/tmp/cyd-test-offline", ignore_errors=True)
    hass.session = FailingSession()
    r = mdi.IconRenderer(hass)
    check(await r.async_render("mdi:lightbulb", 22) is None, "sans Internet : pas d'icône, pas d'erreur")
    check(r._retry_at > 0, "nouvel essai prévu plus tard")
    check(await r.async_render("custom:thing", 22) is None and await r.async_render(None, 22) is None,
          "icônes non MDI ignorées")


async def test_render():
    mdi_dir = os.environ.get("MDI_DIR")
    if not mdi_dir:
        print("MDI_DIR non défini : rendu des icônes non testé")
        return
    hass = make_hass()
    base = pathlib.Path("/tmp/cyd-test-cache")
    shutil.rmtree(base, ignore_errors=True)
    hass.config.path = lambda *p: str(base / "/".join(p))
    cache = base / ".storage" / "cyd_display_mdi"
    cache.mkdir(parents=True)
    shutil.copy(pathlib.Path(mdi_dir) / "fonts" / "materialdesignicons-webfont.ttf", cache / f"mdi-{mdi.MDI_VERSION}.ttf")
    shutil.copy(pathlib.Path(mdi_dir) / "scss" / "_variables.scss", cache / f"mdi-{mdi.MDI_VERSION}.scss")
    hass.session = FailingSession()  # must not be used: the cache is there
    r = mdi.IconRenderer(hass)
    data = await r.async_render("mdi:lightbulb", 22)
    raw = base64.b64decode(data)
    check(len(raw) == 22 * 22, "icône 22 × 22 en niveaux d'alpha")
    check(raw[11 * 22 + 11] > 0 and max(raw) == 255 and raw[0] == 0, "dessin centré, coins vides")
    check(await r.async_render("mdi:lightbulb", 22) is data, "icône déjà rendue : prise dans le cache")
    check(await r.async_render("mdi:nexiste-pas", 22) is None, "icône inconnue : rien")


async def main():
    await test_offline()
    await test_render()
    print("Tous les tests des icônes sont passés.")


if __name__ == "__main__":
    asyncio.run(main())
