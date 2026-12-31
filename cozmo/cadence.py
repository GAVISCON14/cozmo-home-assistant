"""Rythme d'envoi des images et du son vers Cozmo.

PyCozmo envoie 30 trames par seconde, mais le robot en joue 22050 / 744, soit environ 29,64.
Son tampon se remplit donc peu à peu ; une fois plein, il est vidé d'un coup et la phrase en
cours est coupée. Ici, l'envoi suit le rythme du robot et garde une petite avance.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("ha_cozmo.cadence")

PERIODE = 744 / 22050
AVANCE_MIN = 2
AVANCE_MAX = 8
RALENTI = 1.10
ACCELERE = 0.95
PATIENCE = 20.0  # une correction utile prend moins de temps que cela
RECALAGES_MAX = 3


class Cadence:
    """Remplace FPSTimer dans AnimationController : sleep() est appelé après chaque trame."""

    def __init__(self, controleur, horloge=time.perf_counter, dormir=time.sleep) -> None:
        self._ctl = controleur
        self._horloge = horloge
        self._dormir = dormir
        self._prochaine = None
        self._envoyees = 0
        self._base = None
        self._facteur = 1.0
        self._depuis = 0.0
        self._recalages = 0
        self._suivi = True

    def _avance(self):
        """Trames envoyées et pas encore jouées, d'après le compteur du robot."""
        jouees = getattr(self._ctl, "num_audio_frames_played", None)
        if jouees is None:
            return None
        if self._base is None or jouees < self._base:
            self._base = jouees
            self._envoyees = 0
        return self._envoyees - (jouees - self._base)

    def _choisir(self, maintenant: float) -> float:
        avance = self._avance() if self._suivi else None
        if avance is None:
            return 1.0
        milieu = (AVANCE_MIN + AVANCE_MAX) / 2
        facteur = self._facteur
        if avance > AVANCE_MAX:
            facteur = RALENTI
        elif avance < AVANCE_MIN:
            facteur = ACCELERE
        elif (facteur > 1 and avance <= milieu) or (facteur < 1 and avance >= milieu):
            facteur = 1.0
        if facteur != self._facteur:
            self._facteur = facteur
            self._depuis = maintenant
        elif facteur != 1.0 and maintenant - self._depuis > PATIENCE:
            # Le compteur ne réagit pas : tampon vidé entre-temps, ou compteur inutilisable.
            self._recalages += 1
            self._facteur = 1.0
            log.info("avance de %s trames sans effet, recalage %s", avance, self._recalages)
            if self._recalages >= RECALAGES_MAX:
                self._suivi = False
                log.warning("compteur du robot inutilisable, rythme fixe")
            else:
                self._envoyees -= int(avance - milieu)
        return self._facteur

    def sleep(self) -> None:
        maintenant = self._horloge()
        if getattr(self._ctl, "animations_enabled", False):
            self._envoyees += 1
        periode = PERIODE * self._choisir(maintenant)
        if self._prochaine is None:
            self._prochaine = maintenant
        self._prochaine += periode
        retard = maintenant - self._prochaine
        if retard > 0:
            self._prochaine = maintenant  # trop tard : on repart d'ici, sans rafale
            return
        self._dormir(-retard)
