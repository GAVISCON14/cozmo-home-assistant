# cozmo-home-assistant

Application Home Assistant pour piloter un robot Cozmo et afficher des widgets sur son écran.

> **État : essayée avec un vrai Cozmo en version 2458** : voix, visages, conduite, caméra et retour au socle.
> Son écran montre des yeux animés, et du texte avec l'action `ha_cozmo.play` et le nom `texte:Coucou !`.

## Ce que fait l'application

Elle tourne sur la machine de Home Assistant et se connecte au Wi-Fi de Cozmo. Son panneau permet de le faire parler en français, de changer son visage, de lancer des animations, de le conduire et de voir sa caméra.

## L'Atelier

Dans le panneau, l'Atelier sert à créer des numéros brique par brique : visage, voix, texte, lumières du dos, tête, bras, roues, animation, pause. Chaque brique attend la précédente, ou part en même temps si on le coche. Une automatisation lance un numéro avec l'action `ha_cozmo.play` et le nom `numero:Petite fête`. Les numéros restent sur la machine de Home Assistant.

## Le retour au socle

Cozmo revient de mémoire devant son socle, cherche l'étiquette (la batterie avec un éclair) avec sa caméra, corrige sa position, puis fait demi-tour et recule jusqu'aux contacts. Il rentre sur demande, ou seul quand sa batterie est faible (options `retour_auto` et `tension_retour`).

- S'il a été soulevé ou si la connexion a coupé, il a oublié où est son socle : il cherche alors l'étiquette autour de lui, en se déplaçant d'un mètre environ. L'étiquette doit être éclairée et visible.
- Il ne voit pas les obstacles : laissez la zone autour du socle dégagée.
- Ce retour n'a été essayé que sur un robot simulé.
- Les roues n'ont pas encore été essayées sur un vrai Cozmo.

## Ce qu'il faut

- Home Assistant OS, sur un Raspberry Pi (aarch64) ou un PC (amd64) ;
- un Wi-Fi libre pour Cozmo, différent de la connexion utilisée par Home Assistant ;
- un robot Cozmo chargé.

## Installation

Faites d'abord une sauvegarde de Home Assistant.

1. Dans la boutique d'applications de Home Assistant, ouvrez le menu des dépôts et ajoutez `https://github.com/GAVISCON14/cozmo-home-assistant`.
2. Installez **Cozmo**. La première installation est longue, car l'application est construite sur place.
3. Dans la configuration, saisissez le nom et le mot de passe Wi-Fi affichés par Cozmo, puis démarrez.
4. Pour les actions `ha_cozmo` des exemples, installez aussi l'intégration [FCL.HA.CozmoAddon](https://github.com/fclage/FCL.HA.CozmoAddon) et donnez-lui l'adresse `http://172.30.32.1:8790`.

Le mot de passe de Cozmo se saisit uniquement dans Home Assistant. Ne l'écrivez jamais dans ce dépôt, qui est public.

## Exemples

Le dossier [`exemples`](exemples) contient des scripts et des automatisations à copier dans Home Assistant. Remplacez `weather.votre_meteo`, `event.votre_sonnette` et `input_boolean.votre_lave_linge` par vos propres entités.

## Origine et licence

L'application télécharge et adapte [FCL.HA.CozmoAddon](https://github.com/fclage/FCL.HA.CozmoAddon) de Filipe Lage, sous [licence MIT](cozmo/LICENCE-FCL.HA.CozmoAddon.txt). Il s'appuie sur [PyCozmo](https://github.com/zayfod/pycozmo). La méthode du retour au socle vient de [SmartCozmo](https://github.com/sun4git/SmartCozmo).

Les animations d'origine appartiennent à leurs ayants droit. Elles ne sont pas dans ce dépôt : l'application les télécharge au premier démarrage depuis une [archive tierce](https://github.com/cristobalraya/cozmo-archive).

Projet personnel, sans lien avec Anki ni Digital Dream Labs.
