# CYD Display – notes pour reprendre le projet

Écran tactile ESP32-2432S028 (« Cheap Yellow Display ») piloté par Home Assistant.
Dépôt prévu : `JVmaisGpeur/ha-cyd-display` (public). Version en cours : **1.0.0** (pas encore publiée).

## Mise en place (06/12/2026)
Workflows déplacés dans `.github/workflows/`, dépôt git local initialisé (branche `main`), premier commit fait.
Commits avec l'adresse masquée :
`git -c user.name=JVmaisGpeur -c user.email=178809565+JVmaisGpeur@users.noreply.github.com commit -m "..."`
Dépôt public `JVmaisGpeur/ha-cyd-display` créé et poussé le 06/12/2026, CI entièrement verte (firmware compilé pour cyd et cyd_2usb).
Pièges rencontrés : `-D` avec espaces dans platformio.ini → mettre tout le flag entre apostrophes ; hassfest refuse `pillow` dans requirements (fourni par HA) ; GitHub ne reconnaît le MIT que si LICENSE ne contient que le texte MIT (mentions tierces dans NOTICE) ; HACS exige topics + `brand/icon.png`.

## Charte (à respecter dans tout le dépôt)
- Aucune donnée personnelle : pas d'entités, d'adresses IP privées, de noms, d'adresses MAC ni d'e-mails réels.
  Exemples fictifs uniquement (IP de documentation 192.0.2.x, écran `cyd-display-000001`).
  Vérifié par `tests/test_aucune_donnee_personnelle.py`.
- Rien de l'installation de l'auteur codé en dur : tout se configure depuis l'interface de HA.
- Bilingue français/anglais : intégration (translations/fr.json, en.json = strings.json), README.md (FR) + README.en.md, CHANGELOG bilingue.
- Licence MIT signée JVmaisGpeur ; codeowner @JVmaisGpeur.
- Commits signés `JVmaisGpeur <178809565+JVmaisGpeur@users.noreply.github.com>` (adresse masquée GitHub).
- Une version = une entrée en tête du CHANGELOG ; même numéro dans manifest.json, platformio.ini (FW_VERSION) et firmware/web/manifest-*.json (contrôlé par test_coherence).

## Structure
- `custom_components/cyd_display/` : intégration HA (config flow zeroconf + manuel, options flow à menu, entités light/select/sensor/button).
  - `display.py` : construit la mise en page, formate les valeurs, gère les appuis.
  - `client.py` : WebSocket vers l'écran (port 81), reconnexion automatique.
  - `mdi.py` : télécharge une fois la police MDI (jsdelivr), rend les icônes en masques alpha 8 bits.
- `firmware/` : PlatformIO, Arduino + LVGL 8.3.11 + TFT_eSPI. `src/ui.cpp` = interface, `src/main.cpp` = matériel, Wi-Fi, WebSocket, page web.
  - Polices `src/fonts/roboto_*.c` générées par `tools/gen_fonts.py` (Latin-1 + quelques symboles).
  - `web/` : page d'installation ESP Web Tools publiée par `.github/workflows/firmware.yml`.
- `tools/simulator/` : compile la vraie interface (ui.cpp + LVGL) pour PC.
- `tests/` : tests sans HA installé (stubs dans `tests/stubs`).

## Protocole écran ↔ HA (JSON, champ `t`)
HA → écran : `cfg`, `icon`, `layout`, `upd`, `hdr`, `page`, `bl`, `led`, `restart`.
Écran → HA : `hello`, `state`, `press`. Toute évolution doit garder `tests/test_coherence.py` vert.

## Lancer les tests
```bash
python tests/test_logic.py
python tests/test_flow.py
MDI_DIR=/chemin/MaterialDesign-Webfont python tests/test_coherence.py
MDI_DIR=/chemin/MaterialDesign-Webfont python tests/test_icones.py
python tests/test_aucune_donnee_personnelle.py
python tests/test_compatibilite_ha.py
# Écran simulé (captures dans tests/output/) :
git clone --depth 1 -b v8.3.11 https://github.com/lvgl/lvgl.git /tmp/lvgl
git clone --depth 1 -b v7.2.1 https://github.com/bblanchon/ArduinoJson.git /tmp/ArduinoJson
tools/simulator/build.sh "$PWD" /tmp/lvgl /tmp/ArduinoJson tools/simulator/build
CYD_SIM=tools/simulator/build/cyd_sim MDI_DIR=... python tests/test_ecran_simule.py
```
Compiler le firmware : `pio run -d firmware -e cyd` (ou `cyd_2usb`).

## État au 06/12/2026
- Fait et testé localement : intégration (logique, formulaires, cohérence, icônes, données personnelles), interface de l'écran rendue dans le simulateur (captures conformes à la maquette).
- Firmware compilé par la CI (pas de PlatformIO sur le PC). Pas encore essayé sur la vraie carte.
- v1.0.0 publiée le 06/12/2026 : binaires attachés à la release, page d'installation en ligne (https://jvmaisgpeur.github.io/ha-cyd-display/). GitHub Pages activé (source : Actions) ; l'environnement `github-pages` autorise la branche `main` et les tags `v*` (sinon le déploiement d'une release est refusé).
- Reste : essai sur la vraie carte.
- Points à vérifier sur la carte : calibrage du tactile (TOUCH_X/Y_MIN/MAX dans main.cpp), sens du capteur de lumière (GPIO34), couleurs de la variante 2 USB.
- Idée écartée pour la v1.0.0 : réglage du contraste (pas demandé).
