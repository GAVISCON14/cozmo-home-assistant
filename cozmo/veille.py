"""Écran de veille : l'heure, la date, la météo et une température quand Cozmo se repose.

Il s'affiche quand Cozmo est sur son socle et que personne ne lui a rien demandé depuis un moment.
Entre deux tours, ses yeux reviennent quelques secondes. De temps en temps, au hasard, il s'ennuie :
il soupire, lève les yeux au ciel, tapote du bras... Ses roues ne bougent jamais.
La météo et la température viennent de Home Assistant, en lecture seule.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
import threading
import time
import urllib.request

from PIL import Image, ImageDraw

from .retour_socle import SUR_SOCLE

log = logging.getLogger("ha_cozmo.veille")

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
DUREES = {"heure": 10.0, "date": 5.0, "meteo": 6.0, "temperature": 6.0, "yeux": 5.0}
LECTURE_S, PERIME_S = 300.0, 3600.0
ENNUI_S = (150.0, 480.0)      # temps entre deux scènes
NUIT = (20, 8)                # la nuit, les scènes se jouent sans bruit : yeux et texte seulement
BRAS_BAS = 32.0
TETE, TETE_BASSE = 18.0, 12.0   # tête relevée, pour que l'écran se lise ; plus bas, il la relève
API = "http://supervisor/core/api/states/"
LARGEUR, HAUTEUR = 128, 64

DESSINS = {
    "sunny": "soleil", "clear-night": "lune", "partlycloudy": "eclaircie", "cloudy": "nuage", "rainy": "pluie",
    "pouring": "pluie", "lightning": "orage", "lightning-rainy": "orage", "snowy": "neige", "snowy-rainy": "neige",
    "hail": "neige", "fog": "brume", "windy": "vent", "windy-variant": "vent", "exceptional": "nuage",
}


def _tapoter(fois, haut=48.0, pause=0.28):
    return [e for _ in range(fois) for e in (("bras", haut, pause), ("bras", BRAS_BAS, pause))]


# Scènes : (geste, valeur, secondes avant le geste suivant). Le bras reste bas, pour ne pas le faire basculer.
SCENES = {
    "soupir": [("visage", "boredom", 1.0), ("tete", 25, 1.2), ("tete", -15, 0.8), ("texte", "Pff...", 2.2), ("regard", (0, 18), 1.5)],
    "yeux_au_ciel": [("visage", "skepticism", 0.6), ("regard", (-24, 0), 0.4), ("regard", (-16, -20), 0.4), ("regard", (0, -22), 0.5),
                     ("regard", (16, -20), 0.4), ("regard", (24, 0), 0.4), ("regard", (0, 0), 1.0)],
    "impatient": [("visage", "annoyance", 0.8), *_tapoter(5), ("regard", (24, 0), 0.8), ("regard", (-24, 0), 0.8), *_tapoter(3)],
    "faux_dodo": [("visage", "tiredness", 1.2), ("tete", 0, 0.8), ("tete", -8, 0.8), ("tete", -18, 0.8), ("visage", "asleep", 2.5),
                  ("texte", "Zzz...", 2.5), ("visage", "surprise", 0.0), ("tete", 30, 1.5), ("regard", (-24, 0), 0.6), ("regard", (24, 0), 0.8)],
    "ca_suffit": [("visage", "anger", 0.6), ("tete", 20, 0.4), *_tapoter(3, 58.0, 0.35), ("texte", "Grrr !", 1.8), ("visage", "annoyance", 1.0)],
    "gymnastique": [("visage", "happiness", 0.4), *[e for _ in range(3) for e in (("bras", 55.0, 0.0), ("tete", 25, 0.6), ("bras", BRAS_BAS, 0.0), ("tete", -5, 0.6))]],
    "il_y_a_quelqu_un": [("visage", "confusion", 0.6), ("tete", 35, 0.6), ("regard", (-24, 0), 1.0), ("regard", (24, 0), 1.0), ("texte", "Il y a quelqu'un ?", 0.0),
                         ("attendre", None, 4.5), ("visage", "disappointment", 0.4), ("tete", -12, 1.5)],
    "je_m_ennuie": [("visage", "boredom", 0.8), ("texte", "Je m'ennuie...", 3.5), ("tete", -15, 1.0), *_tapoter(2)],
    "idee": [("visage", "neutral", 0.3), ("regard", (0, -22), 1.2), ("tete", 30, 0.5), ("visage", "excitement", 0.8), ("texte", "On joue ?", 2.5), ("bras", 55.0, 0.5), ("bras", BRAS_BAS, 0.3)],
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


class Veille:
    def __init__(self, session, horloge=time.time) -> None:
        env = os.environ.get
        self.session, self._horloge = session, horloge
        self.active = env("COZMO_VEILLE", "1") == "1"
        self._attente = 60.0 * float(env("COZMO_VEILLE_MINUTES") or 5)
        self._entites = {"meteo": (env("COZMO_VEILLE_METEO") or "").strip(),
                         "temperature": (env("COZMO_VEILLE_TEMPERATURE") or "").strip()}
        self._piece = (env("COZMO_VEILLE_PIECE") or "").strip()[:14]
        self._mesures = {}       # nom : (lue à, ce qu'il faut afficher)
        self._debut = None       # début du tour en cours
        self._tour = 0
        self._cache = (None, None)
        self.page = None
        self._muettes = set()
        self._bouge = env("COZMO_VEILLE_ENNUI", "1") == "1"
        self._hasard = random.Random()
        self.scene = None
        self._derniere = None
        if self.active:
            threading.Thread(target=self._s_ennuyer, name="cozmo-ennui", daemon=True).start()
        if self.active and any(self._entites.values()) and os.environ.get("SUPERVISOR_TOKEN"):
            threading.Thread(target=self._lire_souvent, name="cozmo-veille", daemon=True).start()

    # Lecture dans Home Assistant

    def _lire_souvent(self) -> None:
        while True:
            for nom, entite in self._entites.items():
                if entite:
                    self._lire(nom, entite)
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
            self.active and cli is not None and int(getattr(cli, "robot_status", 0) or 0) & SUR_SOCLE
            and not s._sleeping and not s._powering_off and not s._numeros.en_cours
            and not cli.anim_controller.playing_audio and t - s._last_user >= self._attente
        )

    def image(self):
        """(clé, image) à afficher, ou None pour laisser les yeux."""
        t = self._horloge()
        if self.scene or not self.au_repos(t):
            self._debut = self.page = None
            return None
        if self._debut is None:
            self._debut, self._tour = t, 0
        pages = [p for p in DUREES if p not in ("meteo", "temperature") or self._mesure(p, t) is not None]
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
        prochaine, relevee = None, -math.inf
        while True:
            time.sleep(2)
            t = self._horloge()
            angle = getattr(self.session._cli, "head_angle", None)
            if self.au_repos(t) and not self.scene and angle is not None and angle.degrees < TETE_BASSE and t - relevee > 60:
                relevee = t
                self.session.submit("head", angle=TETE, quiet=True)
            if not self._bouge:
                continue
            if not self.au_repos(t):
                prochaine = None
            elif prochaine is None:
                prochaine = t + self._hasard.uniform(*ENNUI_S)
            elif t >= prochaine:
                prochaine = t + self._hasard.uniform(*ENNUI_S)
                self.session.submit("ennui", quiet=True)  # quiet : il est toujours au repos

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

    def s_ennuyer(self, scene="") -> None:
        """Joue une scène, dans le fil du robot. Une demande l'interrompt aussitôt."""
        s = self.session
        cli = s._require_cli()
        if cli is None or not self.au_repos(self._horloge()):
            return
        nom = scene or self._hasard.choice([n for n in SCENES if n != self._derniere])
        heure = time.localtime(self._horloge()).tm_hour
        muet = heure >= NUIT[0] or heure < NUIT[1]
        self.scene = self._derniere = nom
        bouge = False
        log.info("Il s'ennuie : %s%s", nom, " (sans bruit)" if muet else "")
        s._suppress_until = time.time() + 60  # personne d'autre ne change son visage
        try:
            for geste, valeur, duree in SCENES[nom]:
                if geste == "visage":
                    s._do_face(valeur)
                elif geste == "regard":
                    s._ecran.regarder(*valeur, duree + 0.3)
                elif geste == "texte":
                    s._ecran.ecrire(valeur, duree or 4.5)
                elif geste in ("tete", "bras") and not muet:
                    bouge = True
                    (s._do_head if geste == "tete" else s._do_lift)(valeur)
                if not self._patienter(duree):
                    s._ecran.ecrire("")
                    break
        finally:
            self.scene = None
            s._suppress_until = time.time()
            if s._cli is cli:
                s._do_face("neutral")
                if bouge and int(cli.robot_status or 0) & SUR_SOCLE:
                    s._do_lift(BRAS_BAS)
                    s._do_head(TETE)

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
            if self._piece:
                ecrire(self._piece, 64, 12, 120, (20, 18, 16, 14, 12))
                ecrire(valeur, 64, 43, 120, (38, 34, 30))
            else:
                ecrire(valeur, 64, 33, 120, (46, 42, 38, 34))
        return im
