# Cozmo pour Home Assistant

Une application Home Assistant qui fait d'un robot Cozmo un petit compagnon : il parle français, change d'expression, écrit sur son écran, joue des numéros que l'on construit avec des briques, et rentre tout seul sur son socle.

![L'Atelier : à gauche un Cozmo en 3D, à droite les briques du numéro « Disco »](images/atelier.png)

Elle tourne sur la machine de Home Assistant et se connecte au Wi-Fi de Cozmo. Aucun téléphone ni ordinateur ne reste allumé.

> **État : projet personnel, en cours d'essai.** Essayés avec un vrai Cozmo en version 2458 : voix, visages, caméra, commandes vocales, retour au socle, écran de veille, première version de l'Atelier, et spectacles avec leurs sons et leurs yeux d'origine (la vache, le mouton et le tigre vérifiés en entier). Les actions en parallèle, les numéros tout prêts, la bouche et une partie des humeurs et des petits mouvements n'ont encore été essayés qu'avec un robot simulé.

## Le panneau

Le panneau **Cozmo** de Home Assistant tient sur un téléphone. En haut, l'écran de Cozmo et son état. En dessous, cinq onglets :

- **Jouer** : l'accès à l'Atelier et aux réglages de l'écran de veille, plus de trente spectacles rangés par thème, avec les bruits d'origine de Cozmo, et tous les numéros, à lancer d'un doigt ;
- **Visages** : ses 25 expressions ;
- **Parler** : lui faire dire ou écrire un texte ;
- **Phrases** : tout ce qu'on peut lui dire à voix haute, et ce qui le fait réagir tout seul ;
- **Conduire** : la caméra, les roues, le socle, réveiller et éteindre.

Chaque icône répond : elle rebondit quand on la touche, reste entourée de jaune pendant que Cozmo joue, puis affiche ✓. Un ! rouge explique ce qui empêche la demande.

<p>
  <img src="images/panneau-jouer.png" width="32%" alt="L'onglet Jouer : les spectacles pour s'amuser et les animaux, en icônes">
  <img src="images/panneau-visages-parler.png" width="32%" alt="Les onglets Visages, avec les expressions de Cozmo, et Parler, pour lui faire dire ou écrire un texte">
  <img src="images/panneau-conduire.png" width="32%" alt="L'onglet Conduire : la place de la caméra, les flèches et les boutons du socle">
</p>

### Les phrases

L'onglet **Phrases** montre les phrases que l'enceinte vocale connaît pour Cozmo et ce que chacune fait. ▶ en essaie une sans parler.

**Nouvelle phrase** en ajoute une : écrivez ce que vous direz, puis choisissez un numéro de l'Atelier, un spectacle, un texte à dire, ou une automatisation ou un script de Home Assistant. La phrase devient une automatisation ordinaire, nommée « Cozmo – Phrase : … ». Si Speech-to-Phrase est installé, il est relancé tout seul pour l'apprendre, en moins d'une minute sur un Raspberry Pi 5.

En dessous, la liste des automatisations qui font déjà bouger ou parler Cozmo, avec les événements qui les déclenchent. Un interrupteur coupe ou remet **ce que fait Cozmo**, sans arrêter le reste de l'automatisation :

- celui de l'automatisation désactive seulement les actions de Cozmo ;
- celui d'un événement, comme « Lave-linge », n'existe que si l'automatisation ne sert qu'à Cozmo.

Sous chaque phrase et chaque événement, **Ce qu'il fait** montre le détail : son visage, ses lumières, ce qu'il écrit, ce qu'il dit et son spectacle. Quand un texte est choisi au hasard, tous les choix sont affichés.

Couper Cozmo, c'est l'option « Désactiver » de l'éditeur de Home Assistant : le changement s'y voit et s'y annule aussi.

<p>
  <img src="images/phrases-liste.png" width="32%" alt="Les phrases connues, ce que chacune fait, et un bouton pour les essayer">
  <img src="images/phrases-creer.png" width="32%" alt="Une nouvelle phrase, « Cozmo fais la fête », liée au numéro « Disco »">
  <img src="images/phrases-reactions.png" width="32%" alt="Les événements de la maison qui font réagir Cozmo, comme la fin du lave-linge ou la sonnette">
</p>

Quelques règles pour une phrase bien comprise :

- au moins deux mots, sans chiffres : écrivez « dix », pas « 10 » ;
- « Cozmo » est un nom rare, alors « robot » est accepté à sa place dans chaque phrase ;
- une phrase déjà prise par une automatisation est refusée ;
- un spectacle se joue par terre, avec les bruits et les yeux d'origine : sur son socle, Cozmo ne bouge pas.

Seules les phrases créées ici se changent ou se suppriment ici. Les autres se modifient dans Home Assistant.

## L'Atelier

L'Atelier s'ouvre depuis le panneau. On y crée des humeurs, des danses ou des blagues en empilant de grosses briques, assez simples pour un enfant.

1. Touchez une brique en bas : visage, parler, écrire, lumières, tête, bras, rouler, spectacle, attendre, sortir du socle, rentrer au socle.
2. Réglez-la : le Cozmo en 3D montre tout de suite ce qu'elle fait.
3. Touchez **+ en même temps** pour ajouter une action à la même étape : il danse, agite les bras et parle à la fois. Dans une étape, deux briques de la même famille se suivent.
4. **Regarder** joue le numéro à l'écran, **En vrai** le fait jouer par Cozmo, **Garder** l'enregistre.

Pas d'inspiration ? L'onglet **Idées toutes prêtes** propose 14 numéros, comme « Disco » ou « Bonne année ». Ils se jouent tels quels, et peuvent servir de point de départ.

<p>
  <img src="images/atelier-creer.png" width="48%" alt="Un numéro « Bonne année » en briques à côté du Cozmo en 3D, et les onze sortes de briques">
  <img src="images/atelier-idees.png" width="48%" alt="La liste des idées toutes prêtes, et le numéro « Amoureux » ouvert pour être modifié">
</p>

Le Cozmo en 3D donne une bonne idée du résultat, mais les distances, les vitesses et surtout les animations d'origine sont approximatives. Les numéros restent sur la machine de Home Assistant.

Faites-le rouler par terre. Il s'arrête s'il voit un vide devant lui, mais il ne voit rien derrière. Sur son socle, il ne roule pas, sauf avec la brique « Sortir du socle ».

## L'écran

![Les yeux de Cozmo clignent, changent d'expression, puis un texte s'affiche](images/ecran.gif)

Ses yeux clignent, regardent autour de lui et changent d'expression en douceur. Un texte court s'affiche en grand, un texte long défile, puis les yeux reviennent. Les émojis ne s'affichent pas.

Un vrai Cozmo n'a pas de bouche. L'application lui en dessine une quand il parle : elle s'ouvre selon la force de sa voix, sourit ou fait la moue selon son visage. Dans l'onglet **Parler**, choisissez « Quand il parle », « Tout le temps » ou « Jamais ».

![Cozmo parle : content, normal puis fâché, sa bouche suit sa voix](images/bouche.gif)

### L'écran de veille

![L'heure, la date, la météo et la température du salon défilent, puis les yeux reviennent](images/veille.gif)

Sur son socle, après cinq minutes sans demande, Cozmo affiche tour à tour l'heure, la date, la météo et la température d'une pièce. Ses yeux reviennent dès qu'on lui demande quelque chose.

De temps en temps, au hasard, il s'ennuie. Seize humeurs sont proposées, chacune avec son dessin animé : il soupire, râle, s'endort, compte les moutons, joue tout seul, suit une mouche, chantonne... Cochez celles que vous voulez, il en prend une au hasard à chaque fois.

Il peut parler en même temps : « Il y a quelqu'un ? », « Je gagne toujours, contre moi ! »... Chaque phrase se coupe ou se remet, et vous pouvez ajouter les vôtres. Il parle de temps en temps ou à chaque fois.

Entre deux humeurs, il fait de petits mouvements pendant que l'heure ou la météo reste affichée : il fait oui, regarde en l'air, s'étire, bat la mesure... Dix mouvements se cochent un par un, et deux interrupteurs disent si sa tête et son bras ont le droit de bouger, humeurs comprises.

Il ne quitte pas son socle. Pendant les heures calmes, de 20 h à 8 h au départ, il ne parle pas et ne bouge ni la tête ni le bras.

Tout se règle dans le panneau, onglet **Jouer**, puis **L'écran de veille** : les écrans affichés, l'entité météo, le capteur et le nom de la pièce, le délai, la hauteur de la tête, l'ennui, son rythme et les heures calmes. **Essayer**, sous chaque humeur, la joue aussitôt sur Cozmo. Chaque changement s'applique aussitôt, avec un aperçu ; **Montrer sur Cozmo** lance la veille sans attendre. Au départ, il n'y a ni météo ni température : choisissez-les ici.

<p>
  <img src="images/veille-reglages.png" width="32%" alt="Les réglages de l'écran de veille : l'aperçu, les écrans affichés, la météo et la température">
  <img src="images/veille-humeurs.png" width="32%" alt="Les humeurs de l'ennui, en petits dessins animés à cocher, avec un bouton pour les essayer">
  <img src="images/veille-paroles.png" width="32%" alt="Les phrases qu'il dit quand il s'ennuie, avec un interrupteur chacune, et une phrase ajoutée">
  <img src="images/veille-mouvements.png" width="32%" alt="Les petits mouvements de tête et de bras à cocher, montrés sur un Cozmo de profil">
</p>

### L'accès à Home Assistant

L'application utilise l'accès accordé par le superviseur (`homeassistant_api`). Elle lit la météo et la température de la veille, ainsi que vos automatisations et scripts pour l'onglet Phrases. Elle crée, change et supprime ses propres phrases. Dans vos autres automatisations, elle ne touche qu'à l'état activé ou désactivé des actions ou des déclencheurs de Cozmo, quand vous utilisez un interrupteur. Elle relance Speech-to-Phrase après un changement, et n'envoie rien hors de la maison.

## Dans les automatisations

Avec l'intégration `ha_cozmo` (voir l'installation), une automatisation ou un script peut lancer :

| Pour | Action | Donnée |
|---|---|---|
| Jouer un numéro de l'Atelier | `ha_cozmo.play` | `name: "numero:Petite fête"` |
| Écrire sur l'écran | `ha_cozmo.play` | `name: "texte:Coucou !"` |
| Rentrer au socle, en sortir | `ha_cozmo.play` | `name: retour_socle` ou `sortir_socle` |
| Parler | `ha_cozmo.speak` | `text: "Le repas est prêt !"` |
| Changer de visage | `ha_cozmo.set_face` | `expression: happiness` |

Le dossier [`exemples`](exemples) contient des scripts et des automatisations à copier, dont des commandes vocales. Remplacez les entités `votre_…` (`weather.votre_meteo`, `event.votre_sonnette`, `input_boolean.votre_lave_linge`…) par les vôtres.

### Parler à Cozmo

On peut demander quelque chose à Cozmo à voix haute, depuis une enceinte de la maison. L'enceinte écoute et transmet à Home Assistant, qui lance un des scripts de [`exemples/scripts.yaml`](exemples/scripts.yaml) : c'est ensuite Cozmo qui répond ou qui bouge.

#### Avec un Echo 2 sous LibreEcho

[LibreEcho](https://github.com/aslater3/LibreEcho) remplace le logiciel d'Amazon sur un Echo ou un Echo Dot de 2e génération, qui devient une enceinte vocale de Home Assistant.

1. Dans Home Assistant, réglez un assistant vocal en français, avec la reconnaissance de la parole, et ajoutez-y l'enceinte.
2. Copiez les scripts et l'automatisation `cozmo_commandes_vocales` de [`exemples/automatisations.yaml`](exemples/automatisations.yaml).
3. Si vous utilisez Speech-to-Phrase, redémarrez-le pour qu'il apprenne les phrases.

Vous pouvez aussi ajouter vos propres phrases dans l'onglet [Phrases](#les-phrases) du panneau.

Dites le mot de réveil de l'enceinte, puis :

| Dites | Cozmo |
|---|---|
| « Cozmo dis bonjour » | salue |
| « Cozmo danse » | danse, s'il est hors de son socle |
| « Cozmo comment ça va » | donne son humeur |
| « Cozmo raconte une blague » | en raconte une |
| « Cozmo pile ou face » | tire au sort |
| « Cozmo quel temps fait-il » | donne la météo |
| « Cozmo rentre à la maison » | retourne sur son socle |
| « Cozmo sors de ton socle » | en descend |
| « Bonne nuit Cozmo » | s'endort |

« Robot » marche aussi à la place de « Cozmo ». Pour changer une phrase ou en ajouter une, modifiez la liste `command` de l'automatisation. Toute autre enceinte vocale reliée à Home Assistant devrait convenir.

#### Avec Alexa

Une enceinte Alexa ne lit pas l'automatisation ci-dessus : elle lance directement les scripts.

1. Reliez Home Assistant à Alexa, par [Home Assistant Link](https://www.home-assistant.io/integrations/cloud/) (simple, sur abonnement) ou par une [skill à créer soi-même](https://www.home-assistant.io/integrations/alexa.smart_home/) (gratuit, mais plus long).
2. Exposez à Alexa les scripts de Cozmo, avec un nom facile à dire, comme « Danse de Cozmo ». Ils apparaissent dans l'application Alexa sous forme de scènes.
3. Dites « Alexa, active Danse de Cozmo ». Pour une phrase plus naturelle, créez une routine dans l'application Alexa : quand vous dites « Cozmo danse », elle active la scène.

Cette façon de faire suit la documentation de Home Assistant, mais n'a pas encore été essayée avec Cozmo.

### Réagir à la maison

Le script `cozmo_reagir` et l'automatisation `cozmo_reactions_maison` donnent à Cozmo une réaction pour 15 événements : fin du lave-linge ou du lave-vaisselle, porte, garage ou fenêtre ouverte, sonnette, alarme, poêle, jour rouge Tempo, poubelles… Chacune combine un visage, un texte à l'écran, une couleur dans le dos et un geste de la tête et du bras, souvent avec une phrase.

Sur son socle, Cozmo ne joue pas ses animations d'origine : la réaction s'en passe, et en ajoute une quand il est hors du socle. Pour le faire taire, il suffit de couper l'automatisation.

## Le retour au socle

Cozmo revient de mémoire devant son socle, cherche l'étiquette (la batterie avec un éclair) avec sa caméra, corrige sa position, puis fait demi-tour, lève le bras et recule jusqu'aux contacts. Il rentre sur demande, ou seul quand sa batterie est faible (options `retour_auto` et `tension_retour`).

- S'il a été soulevé ou si la connexion a coupé, il a oublié où est son socle : il cherche alors l'étiquette autour de lui, en se déplaçant d'un mètre environ. Il la reconnaît jusqu'à 60 cm environ, si elle est éclairée et visible.
- Il ne voit pas les obstacles : laissez la zone autour du socle dégagée, et calez le socle contre un mur, car Cozmo pousse pour monter.
- Un retour complet a réussi sur un vrai Cozmo. Le retour automatique sur batterie faible n'a pas encore été essayé en vrai.

## Ce qu'il faut

- Home Assistant OS, sur un Raspberry Pi (aarch64) ou un PC (amd64) ;
- un Wi-Fi libre pour Cozmo (voir ci-dessous) ;
- un robot Cozmo chargé.

### Faut-il une clé Wi-Fi ?

Cozmo crée son propre réseau Wi-Fi, et la machine de Home Assistant doit s'y connecter. Ce Wi-Fi ne peut pas servir en même temps à joindre votre box.

| Votre machine Home Assistant est reliée à la box | Pour Cozmo |
|---|---|
| par un câble Ethernet, et elle a le Wi-Fi intégré | Rien à acheter : son Wi-Fi est libre. |
| en Wi-Fi | Ajoutez une clé USB Wi-Fi, ou reliez la machine à la box par un câble. |
| par un câble Ethernet, mais elle n'a pas de Wi-Fi | Ajoutez une clé USB Wi-Fi. |

Une clé USB Wi-Fi est un petit adaptateur réseau à brancher sur la machine, pas une clé de stockage. Certaines clés récentes voient le réseau de Cozmo mais refusent de s'y connecter : la [documentation du projet d'origine](https://github.com/fclage/FCL.HA.CozmoAddon/blob/main/docs/wifi.md) explique lesquelles choisir.

## Installation

Faites d'abord une sauvegarde de Home Assistant.

1. Dans la boutique d'applications de Home Assistant, ouvrez le menu des dépôts et ajoutez `https://github.com/GAVISCON14/cozmo-home-assistant`.
2. Installez **Cozmo**. La première installation est longue, car l'application est construite sur place.
3. Dans la configuration, saisissez le nom et le mot de passe Wi-Fi affichés par Cozmo (levez puis baissez son bras pour les voir). Laissez **Interface Wi-Fi** vide : l'application choisit seule le Wi-Fi libre. Ne la remplissez que si la machine en a plusieurs de libres (`wlan0` est en général le Wi-Fi intégré, `wlan1` la clé USB Wi-Fi). Puis démarrez : au premier démarrage, l'application télécharge la voix et les animations.
4. Pour les automatisations, installez aussi l'intégration [FCL.HA.CozmoAddon](https://github.com/fclage/FCL.HA.CozmoAddon) et donnez-lui l'adresse `http://172.30.32.1:8790`.

Le mot de passe de Cozmo se saisit uniquement dans Home Assistant. Ne l'écrivez jamais dans ce dépôt, qui est public.

## Origine et licence

L'application télécharge et adapte [FCL.HA.CozmoAddon](https://github.com/fclage/FCL.HA.CozmoAddon) de Filipe Lage, sous [licence MIT](cozmo/LICENCE-FCL.HA.CozmoAddon.txt). Il s'appuie sur [PyCozmo](https://github.com/zayfod/pycozmo). Le Cozmo en 3D est dessiné avec [three.js](https://threejs.org), sous licence MIT. Ses bruits d'origine sont rendus lisibles par [ww2ogg](https://github.com/hcs64/ww2ogg), sous licence BSD. La méthode du retour au socle vient de [SmartCozmo](https://github.com/sun4git/SmartCozmo). Le rythme d'envoi s'appuie sur les mesures de [cozmo-stack](https://github.com/jimbuschman/cozmo-stack).

Les animations d'origine appartiennent à leurs ayants droit. Elles ne sont pas dans ce dépôt : l'application les télécharge au premier démarrage depuis une [archive tierce](https://github.com/cristobalraya/cozmo-archive).

Projet personnel, sans lien avec Anki ni Digital Dream Labs.
