# cozmo-home-assistant

Application Home Assistant pour piloter un robot Cozmo et afficher des widgets sur son écran.

> **État : première version, pas encore essayée avec un vrai Cozmo.** PyCozmo 0.9.0, sur lequel elle repose, a réussi un test d'écran et de connexion sur un Cozmo en version 2458.
> L'affichage de texte et de widgets sur son écran n'est pas encore fait.

## Ce que fait l'application

Elle tourne sur la machine de Home Assistant et se connecte au Wi-Fi de Cozmo. Son panneau permet de le faire parler en français, de changer son visage, de lancer des animations, de le conduire et de voir sa caméra.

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
