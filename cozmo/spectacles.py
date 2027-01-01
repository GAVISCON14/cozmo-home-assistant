"""Joue les animations d'origine de Cozmo, au bon rythme, avec son écran.

PyCozmo 0.9.0 ajoute une trame après chaque étape : une animation dure alors jusqu'à deux fois
trop longtemps. Il n'envoie aussi un visage que de temps en temps. Ici, chaque trame (744
échantillons de son, environ 1/30 s) a sa place, et l'écran est calculé au moment de l'envoi.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from types import SimpleNamespace

from pycozmo import anim, anim_encoder, image_encoder, protocol_encoder

from . import sons

log = logging.getLogger("ha_cozmo.spectacles")

TRAME_MS = 744 / 22.05


def _image(visage) -> protocol_encoder.DisplayImage:
    return protocol_encoder.DisplayImage(image=bytes(image_encoder.ImageEncoder(anim.PreprocessedClip.keyframe_to_im(visage)).encode()))


def _parametres(v):
    return [v.center_x, v.center_y, v.scale_x, v.scale_y, v.angle], list(v.left_eye), list(v.right_eye)


def _entre(a, b, part):
    """Le visage entre deux étapes : les yeux glissent de l'une à l'autre."""
    tete, gauche, droite = ([x + part * (y - x) for x, y in zip(p, q)] for p, q in zip(_parametres(a), _parametres(b)))
    return SimpleNamespace(center_x=tete[0], center_y=tete[1], scale_x=tete[2], scale_y=tete[3], angle=tete[4],
                           left_eye=gauche, right_eye=droite)


class Visages:
    """Donne l'image d'une trame, calculée au dernier moment, une trame sur deux."""

    def __init__(self, etapes) -> None:
        self._etapes = sorted(etapes, key=lambda v: v.trigger_time_ms)
        self._i = 0
        self._faite = None
        self._paquet = None

    def __bool__(self) -> bool:
        return bool(self._etapes)

    def a(self, trame):
        return lambda: self._calculer(trame)

    def _calculer(self, trame):
        if self._faite is not None and trame // 2 == self._faite // 2:
            return self._paquet
        self._faite = trame
        try:
            t, e = trame * TRAME_MS, self._etapes
            while self._i + 1 < len(e) and e[self._i + 1].trigger_time_ms <= t:
                self._i += 1
            a = e[self._i]
            b = e[self._i + 1] if self._i + 1 < len(e) else a
            duree = b.trigger_time_ms - a.trigger_time_ms
            part = max(0.0, min(1.0, (t - a.trigger_time_ms) / duree)) if duree > 0 else 0.0
            self._paquet = _image(_entre(a, b, part))
        except Exception as e:  # un visage raté ne doit arrêter ni le son ni les moteurs
            log.warning("visage impossible à dessiner : %s", e)
        return self._paquet


def _gestes(clip):
    """Moteurs et lumières, rangés par trame."""
    roues = sorted((k.trigger_time_ms, k.trigger_time_ms + k.duration_ms) for k in clip.keyframes if isinstance(k, anim_encoder.AnimBodyMotion))
    # Un arrêt des roues ne doit pas couper le mouvement suivant, déjà commencé.
    vrais_arrets = {fin for debut, fin in roues if not any(debut < d <= fin for d, _ in roues)}
    autres = [k for k in clip.keyframes if not isinstance(k, (anim_encoder.AnimProceduralFace, anim_encoder.AnimRobotAudio))]
    prets = anim.PreprocessedClip.from_anim_clip(SimpleNamespace(keyframes=autres)).keyframes
    gestes = defaultdict(list)
    for ms in sorted(prets):
        for p in prets[ms]:
            arret = isinstance(p, protocol_encoder.DriveWheels) and not p.lwheel_speed_mmps and not p.rwheel_speed_mmps
            if not arret or ms in vrais_arrets:
                gestes[round(ms / TRAME_MS)].append(p)
    return gestes


def trames(clip, son=None):
    """Une ligne par trame : (son, image, ordres). « son » est une liste de paquets, un par trame."""
    visages = Visages(k for k in clip.keyframes if isinstance(k, anim_encoder.AnimProceduralFace))
    gestes, son = _gestes(clip), son or []
    fin = max([len(son) - 1, *gestes, *(round(v.trigger_time_ms / TRAME_MS) for v in visages._etapes)])
    return [(son[i] if i < len(son) else None, visages.a(i) if visages else None, tuple(gestes.get(i, ()))) for i in range(fin + 1)]


def jouer(cli, clip) -> None:
    duree = max((k.trigger_time_ms + getattr(k, "duration_ms", 0) for k in clip.keyframes if not isinstance(k, anim_encoder.AnimRobotAudio)), default=0)
    try:
        son = sons.paquets(clip, duree)
    except Exception:  # mieux vaut une animation muette que pas d'animation
        log.exception("son de l'animation indisponible")
        son = []
    suite = trames(clip, son)
    cli.cancel_anim()
    joue = cli.anim_controller.play_anim_frame
    joue(None, None, (protocol_encoder.StartAnimation(anim_id=cli._next_anim_id),))
    cli._next_anim_id += 1
    for trame in suite:
        joue(*trame)
    joue(None, None, (protocol_encoder.EndAnimation(),))
