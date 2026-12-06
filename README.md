# CYD Display

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
![Version](https://img.shields.io/badge/version-1.0.1-blue)

🇬🇧 [English version](README.en.md)

Transformez l'écran tactile **ESP32-2432S028** (surnommé *Cheap Yellow Display*) en petit panneau de commande pour Home Assistant, au style de l'application : tuiles arrondies, icônes MDI, thème sombre.

Tout se règle **depuis Home Assistant** (ordinateur ou application), sans YAML ni recompilation : l'écran ne contient aucune configuration, l'intégration lui envoie la mise en page, les icônes et les valeurs en direct.

![Captures de l'écran (simulateur)](docs/page_energie.png) ![Captures de l'écran (simulateur)](docs/page_tuiles.png)

## Ce que fait l'écran

- **Page Énergie** : jauge de la batterie (niveau et puissance de charge/décharge), production solaire, consommation de la maison, puissance du réseau. Au choix en cartes ou en **flux animé** (les points avancent dans le sens du courant).
- **Pages de tuiles** : jusqu'à 4 tuiles par page, 7 pages au maximum. Un appui bascule une lumière ou un interrupteur, lance une scène ou un script, appuie sur un bouton. Les capteurs sont affichés.
- **Barre du bas** pour changer de page, ou glissement gauche/droite.
- **En-tête** : heure et, au choix, un capteur (température extérieure, période tarifaire affichée HC / HP…), plus deux pastilles de couleur Tempo (aujourd'hui, demain) en option.
- **Page Réglages** (en option) : luminosité, luminosité automatique et mise en veille directement sur l'écran.
- Mise en veille après un délai, luminosité automatique avec le capteur de lumière de la carte.

## Matériel

| Carte | Reconnaissance | Firmware |
|---|---|---|
| ESP32-2432S028R d'origine | 1 seul port micro-USB | `cyd` |
| Variante « 2 USB » | USB-C + micro-USB | `cyd_2usb` |

Si les couleurs ressemblent à un négatif, activez **Inverser les couleurs** dans les réglages d'affichage.

## Installation

### 1. Flasher l'écran

**Le plus simple** : la page d'installation web du projet (Chrome ou Edge sur ordinateur) : `https://jvmaisgpeur.github.io/ha-cyd-display/`. Branchez l'écran en USB et cliquez sur le bouton de votre carte.

**Avec PlatformIO** :

```bash
cd firmware
pio run -e cyd -t upload        # ou -e cyd_2usb
```

Si le flashage ne démarre pas, maintenez **BOOT** pendant le branchement.

### 2. Connecter l'écran au Wi-Fi

Au premier démarrage, l'écran affiche un réseau Wi-Fi `CYD-Display-xxxxxx`. Connectez-vous-y avec votre téléphone, choisissez votre réseau et saisissez le mot de passe.

Pour changer de réseau plus tard : maintenez **BOOT** pendant 3 secondes au démarrage.

### 3. Installer l'intégration

1. HACS → menu ⋮ → **Dépôts personnalisés** → `https://github.com/JVmaisGpeur/ha-cyd-display`, catégorie **Intégration**.
2. Installez **CYD Display**, puis redémarrez Home Assistant.
3. L'écran est **détecté automatiquement** (Paramètres → Appareils et services, rubrique « Découverts ») : la détection ne commence qu'après le redémarrage qui suit l'installation, et peut prendre une à deux minutes. Sinon : **Ajouter une intégration** → CYD Display, et saisissez l'adresse IP affichée sur l'écran.

## Configuration

Paramètres → Appareils et services → CYD Display → **Configurer** :

- **Page Énergie** : choisissez les capteurs (niveau de batterie, puissance batterie, solaire, maison, réseau). Un capteur laissé vide masque sa carte. Des options permettent d'inverser le signe de la batterie ou du réseau.
- **Ajouter / Modifier / Supprimer une page de tuiles** : titre, icône de la barre du bas, puis pour chaque tuile : entité, nom, icône et couleur (facultatifs).
- **Réglages d'affichage** : heure, capteur d'en-tête, pastilles Tempo, page Réglages sur l'écran, mise en veille, luminosité automatique, inversion des couleurs, rotation à 180°.
- **Enregistrer et fermer** : l'écran se met à jour immédiatement.

## Entités créées

| Entité | Rôle |
|---|---|
| Lumière **Rétroéclairage** | Allumer/éteindre l'écran et régler sa luminosité |
| Lumière **LED** | LED RVB au dos de la carte (notifications) |
| Sélection **Page affichée** | Changer de page depuis une automatisation, suit aussi les appuis |
| Capteur **Luminosité ambiante** | Valeur relative du capteur de lumière (0 = sombre, 100 % = clair), valeur brute en attribut `raw` |
| Interrupteur **Luminosité automatique** | Active ou non le réglage par le capteur de lumière |
| Nombre **Luminosité** | Curseur de luminosité de l'écran (avec la luminosité automatique : niveau en pleine lumière) |
| Interrupteur **Réveil à l'approche de la main** | Écran en veille : une main devant le capteur de lumière le rallume, sans le toucher |
| Nombre **Seuil de détection d'approche** | Hausse de la valeur brute du capteur (attribut `raw`) qui réveille l'écran : plus bas = plus sensible (20 par défaut) |
| Nombre **Mise en veille après** | Minutes sans appui avant d'éteindre l'écran (0 = jamais). Un appui le rallume |
| Bouton **Redémarrer** | Redémarre l'écran |
| Mise à jour **Firmware de l'écran** | Propose la dernière version du firmware et l'installe d'un clic (Paramètres → Mises à jour) |

Chaque appui sur une tuile déclenche aussi l'événement `cyd_display_tile_pressed` (`device_id`, `page`, `tile`, `entity_id`), utilisable dans vos automatisations.

## Limites connues (v1.0.0)

- Les icônes sont générées par Home Assistant à partir de la police Material Design Icons, téléchargée une fois (environ 1 Mo) puis gardée en cache. Sans accès Internet au premier lancement, l'écran fonctionne sans icônes et réessaie toutes les 10 minutes.
- Le tactile est résistif : un appui franc (ongle) est plus précis que le bout du doigt.
- La liaison entre Home Assistant et l'écran passe en clair sur le réseau local (WebSocket, port 81). La page `http://<adresse de l'écran>/` affiche l'état et permet une mise à jour du firmware (fichier `*-update.bin` des releases).

## Tests

Les tests tournent sans Home Assistant installé, à chaque envoi sur GitHub :

```bash
python tests/test_logic.py          # mise en page, valeurs, appuis
python tests/test_flow.py           # formulaires d'ajout et de configuration
python tests/test_coherence.py      # traductions, protocole intégration ↔ firmware, versions, polices
python tests/test_icones.py         # rendu des icônes, fonctionnement sans Internet
python tests/test_aucune_donnee_personnelle.py
python tests/test_compatibilite_ha.py
```

`tools/simulator` compile la vraie interface de l'écran (LVGL) pour PC : `tests/test_ecran_simule.py` lui envoie les messages produits par l'intégration, simule des appuis et enregistre des captures dans `tests/output/`.

## Licence

MIT © JVmaisGpeur. Police Roboto : SIL OFL 1.1. Material Design Icons : Apache 2.0.
