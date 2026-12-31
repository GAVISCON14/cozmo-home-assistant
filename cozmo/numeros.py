"""Numéros de Cozmo : des briques empilées dans l'Atelier, rejouées dans l'ordre.

Un numéro est une liste de briques. Une brique attend la fin de la précédente, sauf si celle-ci
est marquée « ensemble » : elles partent alors en même temps.
Comme pour le retour au socle, il s'arrête s'il est soulevé ou s'il voit un vide devant lui.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import time
from pathlib import Path

from .faces import FACE_NAMES
from .personality import ANIM_COMMANDS
from .retour_socle import SOULEVE, SUR_SOCLE, TOMBE, VIDE

log = logging.getLogger("ha_cozmo.numeros")

NUMEROS_MAX, BRIQUES_MAX, FOIS_MAX = 100, 40, 10
VITESSES = {"lente": 40.0, "normale": 80.0, "rapide": 140.0}
TETES = {"bas": -20.0, "droit": 5.0, "haut": 40.0}
BRAS = {"bas": 32.0, "milieu": 60.0, "haut": 92.0}
LUMIERES = ("fixe", "clignote", "respire", "eteint")
ANIMATIONS = tuple(a.id for a in ANIM_COMMANDS)
ROUES = ("avancer", "reculer", "gauche", "droite")
AVEC_SON = ("parler", "animation")
SOCLE = ("sortir_socle", "retour_socle")
PAS_S = 0.04
SILENCE_MAX_S = 1.0


class Arret(Exception):
    pass


def _nombre(b, cle, bas, haut, defaut):
    try:
        v = float(b.get(cle, defaut))
    except (TypeError, ValueError):
        v = math.nan
    if not bas <= v <= haut:
        raise ValueError(f"« {cle} » doit être entre {bas:g} et {haut:g}")
    return round(v, 2)


def _choix(b, cle, liste, defaut):
    v = b.get(cle, defaut)
    if v not in liste:
        raise ValueError(f"« {cle} » inconnu : {v}")
    return v


def _texte(b, maximum):
    t = " ".join(str(b.get("texte") or "").split())
    if not t:
        raise ValueError("il manque un texte")
    if len(t) > maximum:
        raise ValueError(f"texte trop long ({maximum} lettres au plus)")
    return t


def _couleur(b):
    c = str(b.get("couleur") or "#ffffff").lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", c):
        raise ValueError("couleur inconnue")
    return c


SORTES = {
    "visage": lambda b: {"visage": _choix(b, "visage", FACE_NAMES, "neutral")},
    "parler": lambda b: {"texte": _texte(b, 400)},
    "ecrire": lambda b: {"texte": _texte(b, 200), "secondes": _nombre(b, "secondes", 1, 60, 3)},
    "lumieres": lambda b: {"mode": _choix(b, "mode", LUMIERES, "fixe"), "couleur": _couleur(b)},
    "tete": lambda b: {"position": _choix(b, "position", TETES, "droit")},
    "bras": lambda b: {"position": _choix(b, "position", BRAS, "haut")},
    "roues": lambda b: (lambda sens: {
        "sens": sens,
        "valeur": _nombre(b, "valeur", 1, 50, 10) if sens in ROUES[:2] else _nombre(b, "valeur", 5, 720, 90),
        "vitesse": _choix(b, "vitesse", VITESSES, "normale"),
    })(_choix(b, "sens", ROUES, "avancer")),
    "animation": lambda b: {"animation": _choix(b, "animation", ANIMATIONS, "happy")},
    "attendre": lambda b: {"secondes": _nombre(b, "secondes", 0.1, 60, 1)},
    "sortir_socle": lambda b: {},
    "retour_socle": lambda b: {},
}


def verifier(numero) -> dict:
    """Rend un numéro propre, ou lève ValueError avec une phrase à montrer."""
    briques = numero.get("briques")
    if not isinstance(briques, list) or not briques:
        raise ValueError("ajoute au moins une brique")
    if len(briques) > BRIQUES_MAX:
        raise ValueError(f"{BRIQUES_MAX} briques au plus")
    propres = []
    for i, b in enumerate(briques, 1):
        sorte = b.get("sorte") if isinstance(b, dict) else None
        if sorte not in SORTES:
            raise ValueError(f"brique {i} inconnue")
        try:
            propres.append({"sorte": sorte, **SORTES[sorte](b), "ensemble": bool(b.get("ensemble"))})
        except ValueError as e:
            raise ValueError(f"Brique {i} : {e}") from None
    for groupe in groupes(propres):
        sortes = [b["sorte"] for b in groupe]
        if len(sortes) > 1 and set(sortes) & set(SOCLE):
            raise ValueError("sortir du socle et y rentrer se font seuls, pas en même temps qu'une autre brique")
        if sum(s in AVEC_SON for s in sortes) > 1:
            raise ValueError("il ne peut pas faire deux sons en même temps (voix ou animation)")
        if "animation" in sortes and len(sortes) > 1:
            raise ValueError("une animation bouge déjà tout Cozmo : elle se joue seule")
        for s in set(sortes):
            if sortes.count(s) > 1:
                raise ValueError("deux briques pareilles ne peuvent pas se jouer en même temps")
    fois = int(_nombre(numero, "fois", 1, FOIS_MAX, 1))
    return {"fois": fois, "briques": propres}


def nom_propre(nom) -> str:
    nom = " ".join("".join(c if c.isprintable() else " " for c in str(nom or "")).split())
    if not nom:
        raise ValueError("donne un nom à ton numéro")
    if len(nom) > 40:
        raise ValueError("nom trop long (40 lettres au plus)")
    return nom


def groupes(briques):
    courant = []
    for b in briques:
        courant.append(b)
        if not b.get("ensemble"):
            yield courant
            courant = []
    if courant:
        yield courant


def _b(sorte, ensemble=False, **champs):
    return {"sorte": sorte, "ensemble": ensemble, **champs}


EXEMPLES = {
    "Humeur joyeuse": {"fois": 1, "briques": [
        _b("visage", True, visage="happiness"), _b("lumieres", True, mode="respire", couleur="#00c853"),
        _b("tete", position="haut"), _b("parler", texte="Je suis trop content !")]},
    "Petite fête": {"fois": 2, "briques": [
        _b("visage", True, visage="excitement"), _b("lumieres", True, mode="clignote", couleur="#d500f9"),
        _b("bras", position="haut"), _b("roues", sens="gauche", valeur=90, vitesse="rapide"),
        _b("bras", position="bas"), _b("roues", sens="droite", valeur=90, vitesse="rapide")]},
    "Il boude": {"fois": 1, "briques": [
        _b("visage", True, visage="annoyance"), _b("lumieres", True, mode="fixe", couleur="#ff1744"),
        _b("tete", position="bas"), _b("ecrire", texte="Pff...", secondes=3),
        _b("parler", texte="Je boude.")]},
}


class Numeros:
    def __init__(self, session) -> None:
        self.session = session
        self._fichier = Path(os.environ.get("COZMO_NUMEROS") or "/data/cozmo/numeros.json")
        self._verrou = threading.Lock()
        self._annule = threading.Event()
        self.en_cours = None

    # --- enregistrement ---

    def _lire(self) -> dict:
        if not self._fichier.exists():
            return dict(EXEMPLES)
        return json.loads(self._fichier.read_text(encoding="utf-8"))

    def _ecrire(self, tous) -> None:
        self._fichier.parent.mkdir(parents=True, exist_ok=True)
        brouillon = self._fichier.with_suffix(".tmp")
        brouillon.write_text(json.dumps(tous, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(brouillon, self._fichier)

    @staticmethod
    def _trouver(tous, nom):
        return next((n for n in tous if n.casefold() == str(nom or "").strip().casefold()), None)

    def liste(self) -> list:
        with self._verrou:
            return [{"nom": n, **v} for n, v in sorted(self._lire().items(), key=lambda x: x[0].casefold())]

    def enregistrer(self, corps) -> str:
        """« ancien » est le nom avant modification ; vide pour un nouveau numéro."""
        nom, numero = nom_propre(corps.get("nom")), verifier(corps)
        with self._verrou:
            tous = self._lire()
            ancien = self._trouver(tous, corps.get("ancien")) if corps.get("ancien") else None
            meme = self._trouver(tous, nom)
            if meme and meme != ancien:
                raise ValueError(f"« {meme} » existe déjà, choisis un autre nom")
            if ancien:
                del tous[ancien]
            elif len(tous) >= NUMEROS_MAX:
                raise ValueError(f"{NUMEROS_MAX} numéros au plus")
            tous[nom] = numero
            self._ecrire(tous)
        return nom

    def supprimer(self, nom) -> None:
        with self._verrou:
            tous = self._lire()
            trouve = self._trouver(tous, nom)
            if not trouve:
                raise ValueError("ce numéro n'existe plus")
            del tous[trouve]
            self._ecrire(tous)

    # --- jeu, dans le fil du robot ---

    def annuler(self) -> None:
        self._annule.set()

    def fin_annulation(self) -> None:
        self._annule.clear()

    def jouer(self, nom="", briques=None, fois=1) -> None:
        if briques is None:
            with self._verrou:
                tous = self._lire()
            trouve = self._trouver(tous, nom)
            if not trouve:
                raise ValueError(f"numéro inconnu : {nom!r}")
            nom, numero = trouve, verifier(tous[trouve])
        else:
            nom, numero = str(nom or "Essai"), verifier({"briques": briques, "fois": fois})
        cli = self.session._require_cli()
        if cli is None or self._annule.is_set():
            return
        log.info("Numéro « %s » : début", nom)
        self.en_cours = nom
        try:
            for _ in range(numero["fois"]):
                for groupe in groupes(numero["briques"]):
                    self._groupe(cli, groupe)
            log.info("Numéro « %s » : fini", nom)
        except Arret as raison:
            log.info("Numéro « %s » arrêté : %s", nom, raison)
        finally:
            self.en_cours = None
            self.session._suppress_until = time.time() + 30  # son humeur reste un moment

    def _controle(self, cli) -> int:
        if self._annule.is_set():
            raise Arret("arrêt demandé")
        if self.session._cli is not cli or time.time() - (self.session._last_state_ts or 0) > SILENCE_MAX_S:
            raise Arret("connexion perdue")
        return int(cli.robot_status or 0)

    def _groupe(self, cli, groupe) -> None:
        self._controle(cli)
        self.session._last_user = time.time()
        self.session._suppress_until = time.time() + 30
        # La voix demande un court calcul : la préparer d'abord, pour partir tous ensemble.
        ordre = sorted(groupe, key=lambda b: b["sorte"] != "parler")
        finis = [f for f in (getattr(self, "brique_" + b["sorte"])(cli, b) for b in ordre) if f]
        roule = any(b["sorte"] == "roues" for b in groupe)
        try:
            while finis:
                drapeaux = self._controle(cli)
                if roule and drapeaux & (SOULEVE | TOMBE):
                    raise Arret("soulevé")
                if roule and drapeaux & VIDE:
                    raise Arret("vide devant lui")
                finis = [f for f in finis if not f()]
                time.sleep(PAS_S)
        finally:
            if roule:
                cli.stop_all_motors()

    # Chaque brique démarre, puis rend une fonction qui dit si elle est finie.

    @staticmethod
    def _apres(secondes):
        fin = time.monotonic() + secondes
        return lambda: time.monotonic() >= fin

    def brique_visage(self, cli, b):
        self.session._do_face(b["visage"])
        return self._apres(0.4)

    def brique_parler(self, cli, b):
        self.session._do_speak(text=b["texte"])
        return self._silence(cli, 60)

    def _silence(self, cli, limite):
        ctl, debut = cli.anim_controller, time.monotonic()

        def fini():
            passe = time.monotonic() - debut
            occupe = not ctl.queue.is_empty() or ctl.playing_audio or ctl.playing_animation
            return passe > limite or (passe > 0.4 and not occupe)
        return fini

    def brique_ecrire(self, cli, b):
        self.session._ecran.ecrire(b["texte"], b["secondes"])
        reste = self.session._ecran.reste()
        return self._apres(reste)

    def brique_lumieres(self, cli, b):
        import pycozmo

        s = self.session
        rgb = tuple(int(b["couleur"][i:i + 2], 16) for i in (1, 3, 5))
        allume = b["mode"] != "eteint" and any(rgb)
        with s._lock:
            s._backpack_on = allume
            if allume:
                s._backpack_rgb = rgb
        if not allume:
            cli.set_backpack_lights_off()
            return None
        couleur = pycozmo.lights.Color(rgb=rgb).to_int16()
        etat = pycozmo.protocol_encoder.LightState
        if b["mode"] == "fixe":
            lampe = etat(on_color=couleur, off_color=couleur)
        elif b["mode"] == "clignote":
            lampe = etat(on_color=couleur, off_color=0, on_frames=8, off_frames=8)
        else:
            lampe = etat(on_color=couleur, off_color=0, on_frames=10, off_frames=5,
                         transition_on_frames=25, transition_off_frames=25)
        cli.set_all_backpack_lights(lampe)
        return None

    def brique_tete(self, cli, b):
        self.session._do_head(TETES[b["position"]])
        return self._apres(0.6)

    def brique_bras(self, cli, b):
        self.session._do_lift(BRAS[b["position"]])
        return self._apres(0.6)

    def brique_roues(self, cli, b):
        if self._controle(cli) & SUR_SOCLE:
            log.info("Il est sur son socle : il ne roule pas")
            return None
        v, sens = VITESSES[b["vitesse"]], b["sens"]
        p = cli.pose
        x, y, avant = p.position.x, p.position.y, p.rotation.angle_z.degrees
        if sens in ROUES[:2]:
            cible = b["valeur"] * 10
            signe = 1 if sens == "avancer" else -1
            cli.drive_wheels(signe * v, signe * v)
            limite = self._apres(cible / v * 1.5 + 1)
            return lambda: limite() or math.hypot(cli.pose.position.x - x, cli.pose.position.y - y) >= cible - v * 0.05
        v *= 0.75
        signe = 1 if sens == "gauche" else -1
        cli.drive_wheels(-signe * v, signe * v)
        limite = self._apres(b["valeur"] / v * 1.5 + 1)
        etat = {"avant": avant, "tourne": 0.0}

        def fini():
            maintenant = cli.pose.rotation.angle_z.degrees
            etat["tourne"] += signe * ((maintenant - etat["avant"] + 180) % 360 - 180)
            etat["avant"] = maintenant
            return limite() or etat["tourne"] >= b["valeur"] - v * 0.1
        return fini

    def brique_animation(self, cli, b):
        if self._controle(cli) & SUR_SOCLE:
            log.info("Il est sur son socle : pas d'animation")
            return None
        self.session._do_play_command(b["animation"])
        return self._silence(cli, 40)

    def brique_attendre(self, cli, b):
        return self._apres(b["secondes"])

    def brique_sortir_socle(self, cli, b):
        self.session._retour.sortir()

    def brique_retour_socle(self, cli, b):
        self.session._retour.rentrer()

