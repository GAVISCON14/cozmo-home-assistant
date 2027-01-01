"""Rythme d'envoi des images, du son et des gestes vers Cozmo.

Cozmo garde ce qu'il reçoit dans un petit tampon, environ 8 Ko, et en joue une trame toutes les
744 / 22050 s. Si le tampon déborde, il le vide d'un coup : un morceau de son et de mouvement
disparaît. S'il est vide, le son hache. Le robot annonce sans cesse combien d'octets et de trames
il a joués (AnimationState) ; en comptant ce qui part, on sait donc ce qu'il reste dans le tampon.

Les règles de comptage et la limite prudente de 7370 octets viennent des mesures publiées par
https://github.com/jimbuschman/cozmo-stack : numéro et contenu de chaque message de 0x8E à 0x9B,
et une trame par son, par silence et par fin d'animation.
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("ha_cozmo.cadence")

PERIODE = 744 / 22050
OCTETS_MAX = 7370
AVANCE = 8  # trames gardées d'avance, environ 0,27 s
TRAMES_MAX = 14
BLOCAGE = 1.0  # au-delà, le compte est faux : le robot a tout joué depuis longtemps


def _taille(paquet) -> int:
    return 1 + len(paquet)


def _compte(paquet) -> bool:
    return 0x8E <= (getattr(paquet, "id", None) or 0) <= 0x9B


class Cadence:
    """Remplace FPSTimer dans AnimationController : attendre() avant chaque trame, sleep() après."""

    def __init__(self, controleur, horloge=time.perf_counter, dormir=time.sleep) -> None:
        self._ctl = controleur
        self._horloge = horloge
        self._dormir = dormir
        self._prochaine = None
        self._verrou = threading.Lock()
        self._octets = self._trames = 0  # envoyés
        self._base = (0, 0)  # valeur des compteurs du robot quand rien n'était envoyé
        self._joues = None
        conn = controleur.cli.conn
        self._envoyer = conn.send
        conn.send = self._envoi

    def _envoi(self, paquet) -> None:
        # Tout passe ici, y compris les fins d'animation envoyées par d'autres fils.
        if _compte(paquet):
            with self._verrou:
                self._octets += _taille(paquet)
                self._trames += paquet.id in (0x8E, 0x8F, 0x9A)
        self._envoyer(paquet)

    def en_attente(self):
        """(octets, trames) envoyés et pas encore joués, ou None si le robot n'a rien annoncé."""
        cli = self._ctl.cli
        if getattr(self._ctl, "num_audio_frames_played", None) is None:
            return None
        joues = (cli.num_anim_bytes_played, cli.num_audio_frames_played)
        with self._verrou:
            if self._joues is not None and joues[1] < self._joues[1]:
                log.info("compteurs du robot repartis de zéro")
                self._base = (joues[0] - self._octets, joues[1] - self._trames)
            self._joues = joues
            octets = self._octets - (joues[0] - self._base[0])
            trames = self._trames - (joues[1] - self._base[1])
            # Un reste négatif est impossible : les compteurs du robot ne partaient pas de zéro.
            if octets < 0 or trames < 0:
                self._base = (self._base[0] - min(octets, 0), self._base[1] - min(trames, 0))
                octets, trames = max(octets, 0), max(trames, 0)
            return octets, trames

    def attendre(self, son, image, gestes) -> None:
        """Attend que la prochaine trame tienne dans le tampon du robot."""
        cout = sum(_taille(p) for p in (image, *(gestes or ())) if p is not None and _compte(p))
        cout += _taille(son) if son else 1
        debut = self._horloge()
        while True:
            attente = self.en_attente()
            if attente is None or not attente[1] or (attente[0] + cout <= OCTETS_MAX and attente[1] < TRAMES_MAX):
                return
            if self._horloge() - debut > BLOCAGE:
                log.warning("tampon encore plein après %s s (%s octets, %s trames) : compte remis à zéro", BLOCAGE, *attente)
                with self._verrou:
                    self._base = (self._joues[0] - self._octets, self._joues[1] - self._trames)
                return
            self._dormir(0.004)

    def sleep(self) -> None:
        maintenant = self._horloge()
        attente = self.en_attente() if getattr(self._ctl, "animations_enabled", False) else None
        facteur = 1.0 if attente is None else max(0.5, min(1.2, 1 + 0.06 * (attente[1] - AVANCE)))
        if self._prochaine is None:
            self._prochaine = maintenant
        self._prochaine += PERIODE * facteur
        retard = maintenant - self._prochaine
        if retard > 0:
            self._prochaine = maintenant  # trop tard : on repart d'ici, sans rafale
            return
        self._dormir(-retard)
