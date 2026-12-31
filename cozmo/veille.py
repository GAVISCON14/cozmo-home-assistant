"""Écran de veille : l'heure, la date, la météo et une température quand Cozmo se repose.

Il s'affiche quand Cozmo est sur son socle et que personne ne lui a rien demandé depuis un moment.
Entre deux tours, ses yeux reviennent quelques secondes. De temps en temps, au hasard, il s'ennuie :
il prend une des humeurs choisies (humeurs.py) et peut dire une phrase. Ses roues ne bougent jamais.
La météo et la température viennent de Home Assistant, en lecture seule.
Tout se règle dans la page Veille du panneau, et s'applique aussitôt.
"""
from __future__ import annotations

import base64
import json
import logging
import math
import os
import random
import re
import threading
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

from .humeurs import BRAS_BAS, HUMEURS, MOUVEMENTS, dessiner
from .retour_socle import SUR_SOCLE

log = logging.getLogger("ha_cozmo.veille")

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
DUREES = {"heure": 10.0, "date": 5.0, "meteo": 6.0, "temperature": 6.0, "yeux": 5.0}
LECTURE_S, PERIME_S = 300.0, 3600.0
ENNUI_S = {"souvent": (60.0, 180.0), "normal": (150.0, 480.0), "rare": (600.0, 1500.0)}  # temps entre deux scènes
GESTES_S = {"souvent": (20.0, 60.0), "normal": (45.0, 150.0), "rare": (180.0, 480.0)}  # entre deux petits mouvements
MOTEURS, BOUCHES = ("tete", "bras"), ("jamais", "parle", "toujours")
PAROLES = {"toujours": 1.0, "parfois": 0.35}  # combien de fois il parle, quand il s'ennuie
MIENNES_MAX, PAROLE_MAX = 30, 120
PAROLE_S = 12.0               # au plus, pour finir sa phrase après la scène
TETE_ECART = 6.0              # au-delà, il remet sa tête à la hauteur choisie
# « nuit » : heures calmes, de ... à ... ; les scènes s'y jouent sans bruit, yeux et texte seulement.
REGLAGES = {"active": True, "minutes": 5, "pages": list(DUREES), "meteo": "", "temperature": "", "piece": "Salon",
            "ennui": True, "rythme": "normal", "nuit": [20, 8], "tete": 18,
            # muettes : les phrases coupées ; miennes : celles ajoutées dans le panneau, bonnes pour toutes les humeurs.
            "humeurs": list(HUMEURS), "parle": True, "parole": "parfois", "muettes": [], "miennes": [],
            # moteurs : ce qui a le droit de bouger, pour les humeurs comme pour les petits mouvements.
            "bouge": True, "moteurs": list(MOTEURS), "mouvements": list(MOUVEMENTS), "rythme_gestes": "normal", "bouche": "parle"}
API = "http://supervisor/core/api/states/"
LARGEUR, HAUTEUR = 128, 64

DESSINS = {
    "sunny": "soleil", "clear-night": "lune", "partlycloudy": "eclaircie", "cloudy": "nuage", "rainy": "pluie",
    "pouring": "pluie", "lightning": "orage", "lightning-rainy": "orage", "snowy": "neige", "snowy-rainy": "neige",
    "hail": "neige", "fog": "brume", "windy": "vent", "windy-variant": "vent", "exceptional": "nuage",
}


def dessiner_ciel(d, nom, x, y) -> None:
    """Dessin de 52 x 52. Traits épais : une ligne sur deux seulement s'affiche."""
    def nuage(dy=0, bord=0, plein=1):
        for cx, cy, c in ((15, 26, 11 + bord), (28, 19, 14 + bord), (40, 27, 10 + bord)):
            d.ellipse([x + cx - c, y + dy + cy - c, x + cx + c, y + dy + cy + c], fill=plein)
        d.rectangle([x + 13, y + dy + 26, x + 41, y + dy + 37 + bord], fill=plein)

    def soleil(cx, cy, r):
        d.ellipse([x + cx - r, y + cy - r, x + cx + r, y + cy + r], fill=1)
        for i in range(8):
            a = math.pi * i / 4
            d.line([x + cx + math.cos(a) * (r + 4), y + cy + math.sin(a) * (r + 4),
                    x + cx + math.cos(a) * (r + 10), y + cy + math.sin(a) * (r + 10)], fill=1, width=4)

    if nom == "soleil":
        soleil(26, 26, 13)
    elif nom == "lune":
        d.ellipse([x + 6, y + 4, x + 48, y + 46], fill=1)
        d.ellipse([x + 20, y - 2, x + 58, y + 36], fill=0)
    elif nom == "eclaircie":
        soleil(34, 17, 10)
        nuage(13, 3, 0)  # un bord noir détache le nuage du soleil
        nuage(13)
    elif nom == "brume":
        for i, (a, b) in enumerate(((8, 44), (2, 38), (12, 50), (6, 42))):
            d.rectangle([x + a, y + 7 + i * 11, x + b, y + 11 + i * 11], fill=1)
    elif nom == "vent":
        for a, b, h in ((2, 34, 12), (2, 44, 25), (2, 28, 38)):
            d.rectangle([x + a, y + h, x + b, y + h + 4], fill=1)
            d.arc([x + b - 7, y + h - 10, x + b + 7, y + h + 4], 270, 90, fill=1, width=4)
    else:
        nuage(4 if nom == "nuage" else -4)
        if nom == "pluie":
            for i in (14, 27, 40):
                d.line([x + i, y + 38, x + i - 5, y + 50], fill=1, width=4)
        elif nom == "neige":
            for i, h in ((13, 40), (27, 45), (41, 40)):
                d.ellipse([x + i - 4, y + h - 3, x + i + 3, y + h + 4], fill=1)
        elif nom == "orage":
            d.polygon([(x + p, y + q) for p, q in ((30, 32), (17, 45), (25, 45), (20, 56), (37, 40), (28, 40), (34, 32))], fill=1)


def _nombre(valeur):
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def calme(heure, debut, fin) -> bool:
    return debut <= heure < fin if debut <= fin else heure >= debut or heure < fin


def _entier(v, bas, haut) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not bas <= v <= haut:
        raise ValueError(f"un nombre entre {bas} et {haut} est attendu")
    return int(v)


def verifier(corps, avant) -> dict:
    """Les réglages complets, avec les changements demandés."""
    if not isinstance(corps, dict):
        raise ValueError("réglages illisibles")
    r = {**avant}
    for cle, v in corps.items():
        if cle in ("active", "ennui", "parle", "bouge"):
            r[cle] = bool(v)
        elif cle == "minutes":
            r[cle] = _entier(v, 1, 120)
        elif cle == "tete":
            r[cle] = _entier(v, -10, 40)
        elif cle == "pages":
            if not isinstance(v, list) or not set(v) <= set(DUREES):
                raise ValueError("écran inconnu")
            if not v:
                raise ValueError("garde au moins un écran")
            r[cle] = [p for p in DUREES if p in v]
        elif cle in ("meteo", "temperature"):
            v = str(v or "").strip()
            if v and not re.fullmatch(("weather" if cle == "meteo" else "sensor") + r"\.[a-z0-9_]+", v):
                raise ValueError("cette entité ne convient pas")
            r[cle] = v
        elif cle == "piece":
            r[cle] = re.sub(r"\s+", " ", str(v or "")).strip()[:14]
        elif cle == "rythme":
            if v not in ENNUI_S:
                raise ValueError("rythme inconnu")
            r[cle] = v
        elif cle == "rythme_gestes":
            if v not in GESTES_S:
                raise ValueError("rythme inconnu")
            r[cle] = v
        elif cle == "bouche":
            if v not in BOUCHES:
                raise ValueError("choix inconnu")
            r[cle] = v
        elif cle in ("moteurs", "mouvements"):
            tous = MOTEURS if cle == "moteurs" else MOUVEMENTS
            if not isinstance(v, list) or not set(v) <= set(tous):
                raise ValueError("mouvement inconnu")
            r[cle] = [m for m in tous if m in v]
        elif cle == "parole":
            if v not in PAROLES:
                raise ValueError("choix inconnu")
            r[cle] = v
        elif cle == "humeurs":
            if not isinstance(v, list) or not set(v) <= set(HUMEURS):
                raise ValueError("humeur inconnue")
            if not v:
                raise ValueError("garde au moins une humeur, ou coupe « Il s'ennuie »")
            r[cle] = [h for h in HUMEURS if h in v]
        elif cle in ("miennes", "muettes"):
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise ValueError("phrases illisibles")
            v = list(dict.fromkeys(t for t in (" ".join(x.split()) for x in v) if t))
            if any(len(x) > PAROLE_MAX for x in v):
                raise ValueError(f"cette phrase est trop longue, {PAROLE_MAX} lettres au plus")
            if cle == "miennes" and len(v) > MIENNES_MAX:
                raise ValueError(f"{MIENNES_MAX} phrases au plus")
            r[cle] = v[:200]
        elif cle == "nuit":
            if not isinstance(v, list) or len(v) != 2:
                raise ValueError("il faut deux heures")
            r[cle] = [_entier(h, 0, 23) for h in v]
    connues = {*r["miennes"], *(p for _, _, dites in HUMEURS.values() for p in dites)}
    r["muettes"] = [p for p in r["muettes"] if p in connues]
    return r


class Veille:
    def __init__(self, session, horloge=time.time) -> None:
        self.session, self._horloge = session, horloge
        self._fichier = Path(os.environ.get("COZMO_VEILLE") or "/data/cozmo/veille.json")
        self._verrou = threading.Lock()
        self.r = dict(REGLAGES)
        try:
            self.r = verifier(json.loads(self._fichier.read_text(encoding="utf-8")), self.r)
        except FileNotFoundError:
            pass
        except (ValueError, OSError) as e:
            log.warning("Réglages de la veille illisibles (%s) : valeurs de départ", e)
        self._mesures = {}       # nom : (lue à, ce qu'il faut afficher)
        self._debut = None       # début du tour en cours
        self._tour = 0
        self._cache = (None, None)
        self.page = None
        self._muettes = set()
        self._hasard = random.Random()
        self.scene = None        # l'humeur jouée en ce moment
        self.dessin = None       # (dessin, début), à la place des yeux
        self._parle = self._geste = False
        self._mouvement = None
        self._derniere, self._dite = None, None
        threading.Thread(target=self._s_ennuyer, name="cozmo-ennui", daemon=True).start()
        if os.environ.get("SUPERVISOR_TOKEN"):
            threading.Thread(target=self._lire_souvent, name="cozmo-veille", daemon=True).start()

    # Réglages

    def regler(self, corps) -> dict:
        """Change seulement ce qui est donné, l'enregistre et l'applique tout de suite."""
        with self._verrou:
            avant, self.r = self.r, verifier(corps, self.r)
            self._fichier.parent.mkdir(parents=True, exist_ok=True)
            provisoire = self._fichier.with_suffix(".tmp")
            provisoire.write_text(json.dumps(self.r, ensure_ascii=False, indent=1), encoding="utf-8")
            provisoire.replace(self._fichier)
        for nom in ("meteo", "temperature"):
            if self.r[nom] != avant[nom]:
                self._mesures.pop(nom, None)
                self._muettes.discard(nom)
                if self.r[nom]:
                    self._lire(nom, self.r[nom])
        self._cache = (None, None)
        if self.r["tete"] != avant["tete"] and self.au_repos(self._horloge()):
            self.session.submit("head", angle=float(self.r["tete"]), quiet=True)
        return self.etat()

    def essayer(self, humeur="", mouvement="") -> None:
        """Montre la veille, une humeur ou un mouvement, sans attendre."""
        cli = self.session._cli
        if cli is None:
            raise ValueError("Cozmo n'est pas connecté")
        if not self.r["active"]:
            raise ValueError("l'écran de veille est coupé")
        if not int(getattr(cli, "robot_status", 0) or 0) & SUR_SOCLE:
            raise ValueError("pose d'abord Cozmo sur son socle")
        if humeur and humeur not in HUMEURS:
            raise ValueError("humeur inconnue")
        if mouvement and mouvement not in MOUVEMENTS:
            raise ValueError("mouvement inconnu")
        self.session._last_user = 0.0
        if humeur:
            self.session.submit("ennui", scene=humeur, essai=True, quiet=True)
        elif mouvement:
            self.session.submit("mouvement", nom=mouvement, essai=True, quiet=True)

    def etat(self) -> dict:
        """Les réglages, les entités possibles et l'aperçu de chaque écran."""
        choix, t = {"meteo": [], "temperature": []}, self._horloge()
        try:
            for e in self.session._phrases.ha.appeler("states", methode="GET"):
                a, ident = e.get("attributes") or {}, e["entity_id"]
                nom = {"id": ident, "nom": a.get("friendly_name") or ident}
                if ident.startswith("weather."):
                    choix["meteo"].append(nom)
                elif ident.startswith("sensor.") and a.get("device_class") == "temperature":
                    choix["temperature"].append(nom)
        except ValueError as e:
            log.info("Liste des entités indisponible : %s", e)
        for c in choix.values():
            c.sort(key=lambda x: x["nom"].casefold())
        apercu = {}
        for page in DUREES:
            contenu = None if page == "yeux" else self._contenu(page, t)
            if contenu is not None:
                apercu[page] = base64.b64encode(self._dessiner(page, contenu, 0).tobytes()).decode()
        return {"reglages": self.r, "choix": choix, "apercu": apercu,
                "humeurs": [{"id": h, "nom": nom, "phrases": dites} for h, (nom, _, dites) in HUMEURS.items()],
                "mouvements": [{"id": m, "nom": nom, "moteurs": sorted({g[0] for g in gestes})} for m, (nom, gestes) in MOUVEMENTS.items()]}

    # Lecture dans Home Assistant

    def _lire_souvent(self) -> None:
        while True:
            for nom in ("meteo", "temperature"):
                if self.r[nom]:
                    self._lire(nom, self.r[nom])
            time.sleep(LECTURE_S)

    def _lire(self, nom, entite) -> None:
        try:
            demande = urllib.request.Request(API + entite, headers={"Authorization": "Bearer " + os.environ["SUPERVISOR_TOKEN"]})
            with urllib.request.urlopen(demande, timeout=10) as r:
                self.recevoir(nom, json.load(r))
            self._muettes.discard(nom)
        except Exception as e:  # noqa: BLE001 - une mesure absente ne gêne pas les autres écrans
            if nom not in self._muettes:
                self._muettes.add(nom)
                log.warning("%s : lecture impossible (%s)", nom, e)

    def recevoir(self, nom, etat) -> None:
        if nom == "meteo":
            degres = _nombre(etat.get("attributes", {}).get("temperature"))
            dessin = DESSINS.get(etat.get("state"))
            valeur = (dessin, degres) if dessin else None
        else:
            valeur = _nombre(etat.get("state"))
        if valeur is not None:
            self._mesures[nom] = (self._horloge(), valeur)

    def _mesure(self, nom, t):
        lue, valeur = self._mesures.get(nom, (-PERIME_S, None))
        return valeur if t - lue < PERIME_S else None

    # Affichage, appelé pour chaque image

    def au_repos(self, t) -> bool:
        s = self.session
        cli = s._cli
        return bool(
            self.r["active"] and cli is not None and int(getattr(cli, "robot_status", 0) or 0) & SUR_SOCLE
            and not s._sleeping and not s._powering_off and not s._numeros.en_cours
            and (self._parle or not cli.anim_controller.playing_audio) and t - s._last_user >= 60.0 * self.r["minutes"]
        )

    def image(self):
        """(clé, image) à afficher, ou None pour laisser les yeux."""
        t = self._horloge()
        dessin = self.dessin
        if dessin:
            depuis = round(time.monotonic() - dessin[1], 2)
            return (dessin[0], depuis), dessiner(dessin[0], depuis)
        if self.scene or not self.au_repos(t):
            self._debut = self.page = None
            return None
        if self._debut is None:
            self._debut, self._tour = t, 0
        choisies = self.r["pages"]
        pages = [p for p in DUREES if p in choisies and (p not in ("meteo", "temperature") or self._mesure(p, t) is not None)] or ["yeux"]
        passe = t - self._debut
        for page in pages:
            if passe < DUREES[page]:
                break
            passe -= DUREES[page]
        else:
            self._debut, page = t, pages[0]
            self._tour += 1
        self.page = page
        if page == "yeux":
            return None
        # Un léger décalage à chaque tour ménage l'écran.
        cle = (page, self._contenu(page, t), self._tour % 4)
        if cle != self._cache[0]:
            self._cache = (cle, self._dessiner(page, cle[1], (0, 2, 0, -2)[self._tour % 4]))
        return self._cache

    # Scènes d'ennui

    def _s_ennuyer(self) -> None:
        prochaine, geste, relevee = None, None, -math.inf
        while True:
            time.sleep(2)
            t = self._horloge()
            angle = getattr(self.session._cli, "head_angle", None)
            tete, rythme = float(self.r["tete"]), ENNUI_S[self.r["rythme"]]
            if self.au_repos(t) and not self.scene and not self._geste and angle is not None and abs(angle.degrees - tete) > TETE_ECART and t - relevee > 60:
                relevee = t
                self.session.submit("head", angle=tete, quiet=True)
            geste = self._prevoir(geste, t)
            if not self.r["ennui"] or not self.au_repos(t):
                prochaine = None
            elif prochaine is None:
                prochaine = t + self._hasard.uniform(*rythme)
            elif t >= prochaine or prochaine - t > rythme[1]:
                joue, prochaine = t >= prochaine, t + self._hasard.uniform(*rythme)
                if not joue:
                    continue  # le rythme vient de changer
                self.session.submit("ennui", quiet=True)  # quiet : il est toujours au repos

    def _possibles(self) -> list:
        """Les mouvements cochés dont le moteur a le droit de bouger."""
        return [m for m in self.r["mouvements"] if any(g[0] in self.r["moteurs"] for g in MOUVEMENTS[m][1])]

    def _prevoir(self, quand, t):
        """L'heure du prochain petit mouvement. Lance celui qui est arrivé à l'heure."""
        entre = GESTES_S[self.r["rythme_gestes"]]
        if not self.r["bouge"] or not self.au_repos(t) or not self._possibles() or calme(time.localtime(t).tm_hour, *self.r["nuit"]):
            return None
        if quand is None or quand - t > entre[1]:
            return t + self._hasard.uniform(*entre)
        if t < quand or self.scene:
            return quand
        self.session.submit("mouvement", quiet=True)
        return t + self._hasard.uniform(*entre)

    def bouger(self, nom="", essai=False) -> None:
        """Un petit mouvement, dans le fil du robot. L'écran de veille reste affiché."""
        s = self.session
        cli, choix = s._require_cli(), self._possibles()
        if cli is None or not (nom or choix) or not self.au_repos(self._horloge()):
            return
        nom = nom or self._hasard.choice([m for m in choix if m != self._mouvement] or choix)
        self._mouvement, self._geste = nom, True
        log.info("Petit mouvement : %s", nom)
        try:
            for moteur, valeur, duree in MOUVEMENTS[nom][1]:
                if essai or moteur in self.r["moteurs"]:
                    (s._do_head if moteur == "tete" else s._do_lift)(valeur)
                if not self._patienter(duree):
                    break
        finally:
            self._geste = False
            if s._cli is cli and int(cli.robot_status or 0) & SUR_SOCLE:
                s._do_lift(BRAS_BAS)
                s._do_head(float(self.r["tete"]))

    def _derange(self) -> bool:
        """Une vraie demande attend, ou il n'est plus sur son socle."""
        if not self.au_repos(self._horloge()):
            return True
        return any(not (cmd == "face" and k.get("quiet")) for cmd, k in list(self.session._cmd_q.queue))

    def _patienter(self, secondes) -> bool:
        fin = time.monotonic() + secondes
        while time.monotonic() < fin:
            if self._derange():
                return False
            time.sleep(0.04)
        return not self._derange()

    def _choisir_parole(self, humeur, essai) -> str:
        """Une phrase de cette humeur ou une des siennes, sinon rien."""
        r = self.r
        if not r["parle"] or not (essai or self._hasard.random() < PAROLES[r["parole"]]):
            return ""
        dites = [p for p in [*HUMEURS[humeur][2], *r["miennes"]] if p not in r["muettes"]]
        dites = [p for p in dites if p != self._dite] or dites
        self._dite = self._hasard.choice(dites) if dites else None
        return self._dite or ""

    def _finir_de_parler(self, cli) -> None:
        fin = time.monotonic() + PAROLE_S
        while time.monotonic() < fin and (cli.anim_controller.playing_audio or not cli.anim_controller.queue.is_empty()):
            if self._derange():
                return
            time.sleep(0.04)

    def s_ennuyer(self, scene="", essai=False) -> None:
        """Joue une humeur, dans le fil du robot. Une demande l'interrompt aussitôt."""
        s = self.session
        cli = s._require_cli()
        if cli is None or not self.au_repos(self._horloge()):
            return
        choisies = self.r["humeurs"]
        nom = scene or self._hasard.choice([n for n in choisies if n != self._derniere] or choisies)
        heure = time.localtime(self._horloge()).tm_hour
        muet = calme(heure, *self.r["nuit"]) and not essai
        parole = "" if muet else self._choisir_parole(nom, essai)
        self.scene = self._derniere = nom
        bouge = coupe = False
        log.info("Il s'ennuie : %s%s%s", nom, " (sans bruit)" if muet else "", f", « {parole} »" if parole else "")
        s._suppress_until = time.time() + 60  # personne d'autre ne change son visage
        try:
            for geste, valeur, duree in HUMEURS[nom][1]:
                if geste == "visage":
                    s._do_face(valeur)
                elif geste == "regard":
                    s._ecran.regarder(*valeur, duree + 0.3)
                elif geste == "texte":
                    s._ecran.ecrire(valeur, duree)
                elif geste == "dessin":
                    self.dessin = (valeur, time.monotonic()) if valeur else None
                elif geste == "parole" and parole:
                    self._parle = True
                    try:
                        s._do_speak(text=parole)
                    except Exception as e:  # noqa: BLE001 - sans voix, il s'ennuie quand même
                        log.warning("Il n'a pas pu parler : %s", e)
                elif geste in MOTEURS and geste in self.r["moteurs"] and not muet:
                    bouge = True
                    (s._do_head if geste == "tete" else s._do_lift)(valeur)
                coupe = not self._patienter(duree)
                if geste == "dessin" and duree:
                    self.dessin = None
                if coupe:
                    s._ecran.ecrire("")
                    break
            if self._parle and not coupe:
                self._finir_de_parler(cli)
        finally:
            if self._parle and self._derange():
                cli.anim_controller.queue.clear()  # la demande passe avant la fin de sa phrase
            self.scene = self.dessin = None
            self._parle = False
            s._suppress_until = time.time()
            if s._cli is cli:
                s._do_face("neutral")
                if bouge and int(cli.robot_status or 0) & SUR_SOCLE:
                    s._do_lift(BRAS_BAS)
                    s._do_head(float(self.r["tete"]))

    def _contenu(self, page, t):
        ici = time.localtime(t)
        if page == "heure":
            return f"{ici.tm_hour}:{ici.tm_min:02d}"
        if page == "date":
            jour = "1er" if ici.tm_mday == 1 else str(ici.tm_mday)
            return JOURS[ici.tm_wday], f"{jour} {MOIS[ici.tm_mon - 1]}"
        return self._mesure(page, t)

    def _dessiner(self, page, contenu, dx):
        from .ecran import _police

        im = Image.new("1", (LARGEUR, HAUTEUR))
        d = ImageDraw.Draw(im)

        def ecrire(texte, x, y, place, tailles):
            for taille in tailles:
                if _police(taille).getlength(texte) <= place:
                    break
            d.text((x + dx, y), texte, font=_police(taille), fill=1, anchor="mm")

        if page == "heure":
            ecrire(contenu, 64, 33, 118, (46, 44, 42, 40, 38))
        elif page == "date":
            ecrire(contenu[0], 64, 17, 120, (26, 24, 22))
            ecrire(contenu[1], 64, 46, 122, (26, 24, 22, 20, 18, 17, 16, 15))
        elif page == "meteo":
            dessin, degres = contenu
            if degres is None:
                dessiner_ciel(d, dessin, 38 + dx, 6)
            else:
                dessiner_ciel(d, dessin, 6 + dx, 6)
                ecrire(f"{round(degres) or 0}°", 94, 33, 60, (38, 34, 30, 26, 22))
        else:
            valeur = f"{contenu:.1f}°".replace(".", ",")
            if self.r["piece"]:
                ecrire(self.r["piece"], 64, 12, 120, (20, 18, 16, 14, 12))
                ecrire(valeur, 64, 43, 120, (38, 34, 30))
            else:
                ecrire(valeur, 64, 33, 120, (46, 42, 38, 34))
        return im
