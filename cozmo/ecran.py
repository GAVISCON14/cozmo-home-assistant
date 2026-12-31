"""Écran de Cozmo : des yeux vivants, et du texte.

Remplace le générateur de visages de PyCozmo. paquet() est appelé à chaque trame envoyée au
robot (environ 30 par seconde), sauf pendant une animation : le calcul reste donc léger, et
l'image déjà codée est rendue telle quelle quand rien ne change.
"""
from __future__ import annotations

import logging
import math
import random
import re
import threading
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pycozmo import image_encoder, procedural_face, protocol_encoder

from .faces import expression_factory

log = logging.getLogger("ha_cozmo.ecran")

LARGEUR, HAUTEUR = 128, 64      # le robot n'affiche qu'une ligne sur deux : 128 x 32 envoyés
POLICE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
IMAGE_S = 1 / 15                # une image calculée toutes les deux trames suffit
EXPRESSION_S = 0.35             # passage d'une expression à une autre
REGARD_S = 0.12                 # un coup d'œil est rapide
CLIGNE_S = 0.28
CALMES = ("asleep",)            # yeux fermés : ni regard ni clignement
TAILLES_UNE, TAILLES_DEUX = (46, 40, 34, 30, 26, 24), (26, 23, 20)
TAILLE_DEFILE, DEFILE_PX_S = 40, 55.0
MARGE = 3
TEXTE_MAX = 200


def _doux(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _police(taille: int):
    return ImageFont.truetype(POLICE, taille)


def _dessiner(lignes, police, largeur=LARGEUR):
    im = Image.new("1", (largeur, HAUTEUR))
    d = ImageDraw.Draw(im)
    pas = HAUTEUR / len(lignes)
    for i, ligne in enumerate(lignes):
        d.text((largeur / 2, pas * (i + 0.5)), ligne, font=police, fill=1, anchor="mm")
    return im


def _couper(mots, police, place):
    """Coupe en deux lignes les plus égales possible, ou None si cela ne tient pas."""
    choix = []
    for i in range(1, len(mots)):
        a, b = " ".join(mots[:i]), " ".join(mots[i:])
        large = max(police.getlength(a), police.getlength(b))
        if large <= place:
            choix.append((large, (a, b)))
    return min(choix)[1] if choix else None


def mettre_en_page(texte: str):
    """Rend (image, défile). Une grande ligne, sinon deux, sinon un bandeau qui défile."""
    place = LARGEUR - 2 * MARGE
    for taille in TAILLES_UNE:
        police = _police(taille)
        if police.getlength(texte) <= place:
            return _dessiner([texte], police), False
    mots = texte.split(" ")
    for taille in TAILLES_DEUX:
        lignes = _couper(mots, _police(taille), place)
        if lignes:
            return _dessiner(lignes, _police(taille)), False
    police = _police(TAILLE_DEFILE)
    return _dessiner([texte], police, math.ceil(police.getlength(texte)) + 2 * MARGE), True


def nettoyer(texte) -> str:
    """Une seule ligne, sans émojis ni caractères invisibles, que la police ne sait pas dessiner."""
    propre = "".join(c if c.isprintable() and ord(c) < 0x2600 else " " for c in str(texte))
    propre = " ".join(propre.split())[:TEXTE_MAX]
    return re.sub(r" (?=[!?:;%€»])", "\u00a0", propre)  # le signe reste avec son mot


class Ecran:
    def __init__(self, horloge=time.monotonic, hasard=None) -> None:
        self._horloge = horloge
        self._hasard = hasard or random.Random()
        self._verrou = threading.Lock()
        self._ctl = None
        self._nom = "neutral"
        self._cible = self._parametres("neutral")
        self._depart = list(self._cible)
        self._change = -10.0
        self._regard_avant = self._regard = (0.0, 0.0)
        self._regard_a = -10.0
        self._regard_suivant = 0.0
        self._cligne_a = -10.0
        self._cligne_suivant = 0.0
        self._texte = None      # (image, défile, début, fin)
        self._calcule = -10.0
        self._cle = None
        self._paquet = None
        self._panne = False
        self.veille = None      # écran de repos (veille.py)

    # Commandes

    def brancher(self, cli) -> None:
        """Prend la main sur l'écran de cette connexion. Peut être appelé plusieurs fois."""
        ctl = cli.anim_controller
        if ctl is not self._ctl:
            self._ctl = ctl
            ctl._get_face_image = self.paquet
        cli.enable_procedural_face(True)

    def visage(self, nom: str) -> None:
        cible = self._parametres(nom)
        with self._verrou:
            if nom == self._nom:
                return
            t = self._horloge()
            self._depart = self._melange(t)
            self._cible, self._nom, self._change = cible, nom, t

    def regarder(self, dx, dy, duree) -> None:
        """Tourne les yeux d'un côté pendant un moment."""
        with self._verrou:
            t = self._horloge()
            self._regard_avant, self._regard, self._regard_a = self._regard, (dx, dy), t
            self._regard_suivant = t + duree

    def ecrire(self, texte, duree=None) -> None:
        """Affiche un texte, puis rend la place aux yeux. Un texte vide l'efface."""
        texte = nettoyer(texte)
        if not texte:
            with self._verrou:
                self._texte = None
            return
        image, defile = mettre_en_page(texte)
        if defile:
            passage = (image.width + LARGEUR) / DEFILE_PX_S
            tours = max(1, round(float(duree) / passage)) if duree else 1
            duree = passage * tours
        else:
            duree = max(1.0, min(600.0, float(duree))) if duree else max(4.0, 1.5 + 0.12 * len(texte))
        with self._verrou:
            t = self._horloge()
            self._texte = (image, defile, t, t + duree)

    def reste(self) -> float:
        with self._verrou:
            return max(0.0, self._texte[3] - self._horloge()) if self._texte else 0.0

    # Images

    @staticmethod
    def _parametres(nom):
        return list(expression_factory(nom)().params)

    def _melange(self, t):
        x = _doux((t - self._change) / EXPRESSION_S)
        return [a + x * (b - a) for a, b in zip(self._depart, self._cible)]

    def _vivre(self, t):
        """Décide des prochains coups d'œil et clignements. Rend (regard, ouverture des yeux)."""
        if self._nom in CALMES:
            return (0.0, 6.0 * math.sin(t * 1.3)), 1.0  # il respire
        r = self._hasard
        if t >= self._regard_suivant:
            self._regard_avant, self._regard_a = self._regard, t
            # Il revient souvent regarder devant lui.
            self._regard = (0.0, 0.0) if r.random() < 0.4 else (r.uniform(-24, 24), r.uniform(-22, 22))
            self._regard_suivant = t + r.uniform(0.7, 3.0)
        if t >= self._cligne_suivant:
            self._cligne_a = t
            # Parfois deux clignements de suite.
            self._cligne_suivant = t + (0.4 if r.random() < 0.15 else r.uniform(2.0, 6.0))
        x = _doux((t - self._regard_a) / REGARD_S)
        regard = tuple(a + x * (b - a) for a, b in zip(self._regard_avant, self._regard))
        phase = (t - self._cligne_a) / CLIGNE_S
        ouvert = max(0.06, abs(2 * phase - 1)) if 0 <= phase < 1 else 1.0
        return regard, ouvert

    def _yeux(self, t):
        params = self._melange(t)
        (dx, dy), ouvert = self._vivre(t)
        if getattr(self._ctl, "playing_audio", False):
            ouvert *= 1 + 0.10 * math.sin(t * 17)  # ses yeux bougent quand il parle
        cle = tuple(round(p, 2) for p in params) + (round(dx), round(dy), round(ouvert, 2))
        if cle == self._cle:
            return None
        visage = procedural_face.ProceduralFace(params)
        visage.center_x += dx
        visage.center_y += dy
        for oeil in visage.eyes:
            oeil.scale_y *= ouvert
        return cle, visage.render()

    def _lettres(self, t):
        image, defile, debut, _ = self._texte
        if not defile:
            cle = ("texte", debut)
            return None if cle == self._cle else (cle, image)
        x = int((t - debut) * DEFILE_PX_S) % (image.width + LARGEUR) - LARGEUR
        cle = ("texte", debut, x)
        if cle == self._cle:
            return None
        fenetre = Image.new("1", (LARGEUR, HAUTEUR))
        fenetre.paste(image, (-x, 0))
        return cle, fenetre

    def image(self, t):
        """Nouvelle image de 128 x 64, ou None si rien n'a changé."""
        with self._verrou:
            if self._texte and t >= self._texte[3]:
                self._texte = None
            repos = self.veille.image() if self.veille and not self._texte else None
            if repos:
                neuve = None if repos[0] == self._cle else repos
            else:
                neuve = self._lettres(t) if self._texte else self._yeux(t)
            if neuve is None:
                return None
            self._cle = neuve[0]
            return neuve[1]

    def paquet(self):
        t = self._horloge()
        if self._paquet is not None and t - self._calcule < IMAGE_S * 0.9:
            return self._paquet
        self._calcule = t
        try:
            im = self.image(t)
            if im is not None:
                code = image_encoder.ImageEncoder(Image.fromarray(np.array(im)[::2])).encode()
                self._paquet = protocol_encoder.DisplayImage(image=bytes(code))
        except Exception:  # l'écran ne doit jamais arrêter l'envoi du son et des ordres
            if not self._panne:
                self._panne = True
                log.exception("image de l'écran impossible à calculer")
        return self._paquet
