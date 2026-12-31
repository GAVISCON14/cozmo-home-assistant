"""Numéros de Cozmo : des briques empilées dans l'Atelier, rejouées dans l'ordre.

Un numéro est une suite d'étapes. Une brique marquée « ensemble » est dans la même étape que la
suivante. Dans une étape, tout part en même temps, mais les briques d'une même famille se suivent :
trois « rouler » se jouent l'une après l'autre pendant que les bras bougent.
Un mouvement « en boucle » dure aussi longtemps que le reste de l'étape.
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
# Animations d'origine de Cozmo, en plus de celles du compagnon.
SPECTACLES = {
    "chat": "CodeLabCat", "chien": "CodeLabDog", "canard": "CodeLabDuck", "poule": "CodeLabChicken",
    "coq": "CodeLabRooster", "vache": "CodeLabCow", "mouton": "CodeLabSheep", "grenouille": "CodeLabFrog",
    "elephant": "CodeLabElephant", "tigre": "CodeLabTiger", "serpent": "CodeLabRattleSnake",
    "pompier": "CodeLabFireTruck", "vampire": "CodeLabVampire", "zombie": "CodeLabZombie", "goule": "CodeLabGhoul",
    "fete": "CodeLabPartyTime", "orchestre": "CodeLabConducting", "youhou": "CodeLabWhee1", "bavard": "CodeLabChatty",
    "oui": "CodeLabYes", "non": "CodeLabNo", "sais_pas": "CodeLabIDK", "reflechir": "CodeLabThinking",
    "etonne": "CodeLabSurprise", "peur": "CodeLabScaredCozmo", "beurk": "CodeLabYuck", "enerve": "CodeLabFrustrated",
    "perdu": "CodeLabLose", "eternuer": "CodeLabSneeze", "hoquet": "CodeLabHiccup", "tournis": "CodeLabDizzy",
}
ANIMATIONS = tuple(a.id for a in ANIM_COMMANDS) + tuple(SPECTACLES)
ROUES = ("avancer", "reculer", "gauche", "droite", "danse")
SEULES = {"animation": "un spectacle bouge déjà tout Cozmo", "sortir_socle": "sortir du socle se fait seul",
          "retour_socle": "rentrer au socle se fait seul"}
REMUE = {"tete": (0.0, 35.0), "bras": (40.0, 85.0)}  # les deux bouts d'un mouvement en boucle
REMUE_S, DANSE_DEG = 0.45, 22.0
BOUCLE_S = 2.0  # durée la plus courte d'une boucle
CHANGE_S = 1.2  # visage ou lumière suivis d'un autre dans la même étape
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
    "tete": lambda b: {"position": _choix(b, "position", (*TETES, "remue"), "droit")},
    "bras": lambda b: {"position": _choix(b, "position", (*BRAS, "remue"), "haut")},
    "roues": lambda b: (lambda sens: {
        "sens": sens,
        "valeur": _nombre(b, "valeur", 1, 50, 10) if sens in ROUES[:2] else _nombre(b, "valeur", 5, 720, 90) if sens != "danse" else 0,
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
        for b in groupe:
            if len(groupe) > 1 and b["sorte"] in SEULES:
                raise ValueError(f"{SEULES[b['sorte']]} : mets cette brique dans une étape à part")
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


def _boucle(b):
    return b.get("position") == "remue" or b.get("sens") == "danse"


def _lum(mode, couleur):
    return _b("lumieres", True, mode=mode, couleur=couleur)


def _spectacle(nom):
    return _b("animation", animation=nom)


_BRAS, _TETE, _DANSE = (_b("bras", True, position="remue"), _b("tete", True, position="remue"),
                        _b("roues", True, sens="danse", vitesse="normale"))

# Numéros tout faits. Un numéro gardé sous le même nom passe avant.
MODELES = {
    "Bonne année": ("🎆", 1, [
        _lum("clignote", "#ffd600"), *(_b("ecrire", True, texte=str(n), secondes=1) for n in (5, 4, 3, 2)),
        _b("ecrire", True, texte="1", secondes=1), _b("tete", position="haut"),
        _b("visage", True, visage="excitement"), _lum("clignote", "#d500f9"), _BRAS, _DANSE,
        _b("parler", texte="Bonne année ! Bonne année à tous !"),
        _b("ecrire", True, texte="Bonne année !", secondes=4), _b("bras", position="bas"),
        _spectacle("fete")]),
    "Disco": ("🪩", 1, [
        _b("visage", True, visage="excitement"), _lum("clignote", "#d500f9"), _BRAS, _TETE, _DANSE,
        _b("parler", texte="C'est parti pour la disco !"),
        _lum("clignote", "#00e5ff"), _BRAS, _b("roues", True, sens="gauche", valeur=360, vitesse="rapide"),
        _b("roues", sens="droite", valeur=360, vitesse="rapide"),
        _lum("clignote", "#ffd600"), _TETE, _DANSE, _b("attendre", secondes=3),
        _b("bras", position="bas")]),
    "Petite fête": ("🎉", 2, [
        _b("visage", True, visage="excitement"), _lum("clignote", "#d500f9"),
        _b("bras", position="haut"), _b("roues", sens="gauche", valeur=90, vitesse="rapide"),
        _b("bras", position="bas"), _b("roues", sens="droite", valeur=90, vitesse="rapide")]),
    "Bon anniversaire": ("🎂", 1, [
        _b("visage", True, visage="happiness"), _lum("respire", "#ff4081"), _BRAS,
        _b("parler", texte="Joyeux anniversaire ! Joyeux anniversaire !"),
        _b("ecrire", True, texte="Joyeux anniversaire", secondes=4), _b("tete", position="haut"),
        _spectacle("celebrate")]),
    "Humeur joyeuse": ("😄", 1, [
        _b("visage", True, visage="happiness"), _lum("respire", "#00c853"),
        _b("tete", position="haut"), _b("parler", texte="Je suis trop content !")]),
    "Il boude": ("😤", 1, [
        _b("visage", True, visage="annoyance"), _lum("fixe", "#ff1744"),
        _b("tete", position="bas"), _b("ecrire", texte="Pff...", secondes=3), _b("parler", texte="Je boude.")]),
    "Amoureux": ("😍", 1, [
        _b("visage", True, visage="pleading"), _lum("respire", "#ff4081"), _b("tete", True, position="haut"),
        _b("roues", True, sens="avancer", valeur=6, vitesse="lente"), _b("parler", texte="Je t'aime beaucoup, tu sais."),
        _BRAS, _b("ecrire", texte="Je t'aime", secondes=3), _b("bras", position="bas")]),
    "Voiture de police": ("🚓", 1, [
        _b("visage", True, visage="suspicion"), _lum("clignote", "#2962ff"),
        _b("parler", True, texte="Pin pon ! Pin pon ! Pin pon !"),
        _b("roues", True, sens="avancer", valeur=20, vitesse="rapide"),
        _b("roues", sens="gauche", valeur=180, vitesse="rapide"),
        _TETE, _b("roues", True, sens="avancer", valeur=20, vitesse="rapide"),
        _b("roues", sens="gauche", valeur=180, vitesse="rapide"),
        _b("parler", texte="Circulez, il n'y a rien à voir.")]),
    "Bouh !": ("👻", 1, [
        _b("visage", True, visage="suspicion"), _lum("respire", "#ffffff"), _b("tete", True, position="bas"),
        _b("roues", sens="avancer", valeur=5, vitesse="lente"),
        _b("visage", True, visage="fury"), _lum("clignote", "#ff1744"), _b("bras", True, position="haut"),
        _b("tete", True, position="haut"), _b("parler", texte="Bouh !"),
        _b("visage", True, visage="happiness"), _b("bras", True, position="bas"), _b("parler", texte="Je t'ai fait peur ?")]),
    "Le zoo": ("🦁", 1, [
        _b("parler", texte="Le chat !"), _spectacle("chat"), _b("parler", texte="La vache !"), _spectacle("vache"),
        _b("parler", texte="Le canard !"), _spectacle("canard"), _b("parler", texte="Et l'éléphant !"), _spectacle("elephant")]),
    "La toupie": ("🌀", 1, [
        _b("visage", True, visage="excitement"), _lum("clignote", "#00e5ff"), _b("bras", True, position="haut"),
        _b("roues", sens="gauche", valeur=720, vitesse="rapide"),
        _b("visage", True, visage="confusion"), _b("bras", True, position="bas"), _b("tete", position="bas"),
        _spectacle("tournis")]),
    "À table !": ("🍽️", 1, [
        _b("visage", True, visage="excitement"), _lum("clignote", "#ff6d00"), _BRAS, _TETE, _b("parler", texte="À table ! C'est prêt !"),
        _b("ecrire", texte="À table !", secondes=4), _b("bras", position="bas")]),
    "Bravo !": ("🏆", 1, [
        _b("visage", True, visage="amazement"), _lum("clignote", "#ffd600"), _BRAS, _DANSE,
        _b("parler", texte="Bravo ! Tu es le meilleur !"), _spectacle("celebrate")]),
    "Bonne nuit": ("🌙", 1, [
        _b("visage", True, visage="tiredness"), _lum("respire", "#2962ff"), _b("tete", True, position="bas"),
        _b("parler", texte="Je suis fatigué. Bonne nuit !"),
        _b("visage", True, visage="asleep"), _b("attendre", secondes=4), _b("lumieres", mode="eteint", couleur="#000000")]),
}
MODELES = {nom: {"icone": i, "fois": f, "briques": b} for nom, (i, f, b) in MODELES.items()}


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
            return {}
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

    def modeles(self) -> list:
        with self._verrou:
            tous = self._lire()
        return [{"nom": n, **v} for n, v in MODELES.items() if not self._trouver(tous, n)]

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
            if not self._trouver(tous, nom):
                tous = MODELES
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
        # La voix demande un court calcul : une seule voix par étape, préparée avant de partir.
        pistes = {}
        for b in sorted(groupe, key=lambda b: b["sorte"] != "parler"):
            pistes.setdefault(b["sorte"], []).append(b)
        if len(pistes.get("parler", ())) > 1:
            pistes["parler"] = [{"sorte": "parler", "texte": " ".join(b["texte"] for b in pistes["parler"])}]
        etape = {"debut": time.monotonic(), "reste": sum(not _boucle(p[-1]) for p in pistes.values())}
        en_cours = {}  # pour chaque famille : est-ce fini ?, ses briques, celle qui joue
        try:
            for sorte, briques in pistes.items():
                en_cours[sorte] = [self._partir(cli, briques, 0, etape), briques, 0]
            etape["debut"] = time.monotonic()
            while en_cours:
                drapeaux = self._controle(cli)
                if "roues" in en_cours and drapeaux & (SOULEVE | TOMBE):
                    raise Arret("soulevé")
                if "roues" in en_cours and drapeaux & VIDE:
                    raise Arret("vide devant lui")
                for sorte, (fini, briques, i) in list(en_cours.items()):
                    if fini and not fini():
                        continue
                    if i + 1 < len(briques):
                        en_cours[sorte] = [self._partir(cli, briques, i + 1, etape), briques, i + 1]
                        continue
                    del en_cours[sorte]
                    if sorte == "roues":
                        cli.drive_wheels(0.0, 0.0)  # les bras et la tête continuent
                    if not _boucle(briques[-1]):
                        etape["reste"] -= 1
                time.sleep(PAS_S)
        except BaseException:
            cli.stop_all_motors()
            raise

    def _partir(self, cli, briques, i, etape):
        """Lance la brique et rend la fonction qui dit si elle est finie."""
        b, suivie = briques[i], i + 1 < len(briques)
        if _boucle(b):
            if suivie:
                fin = self._apres(BOUCLE_S)
            else:
                fin = lambda: etape["reste"] <= 0 and time.monotonic() - etape["debut"] >= BOUCLE_S  # noqa: E731
            return self._danser(cli, b, fin) if b["sorte"] == "roues" else self._remuer(b, fin)
        fini = getattr(self, "brique_" + b["sorte"])(cli, b)
        return self._apres(CHANGE_S) if suivie and b["sorte"] in ("visage", "lumieres") else fini

    def _remuer(self, b, fin):
        bouger = self.session._do_head if b["sorte"] == "tete" else self.session._do_lift
        bas, haut = REMUE[b["sorte"]]
        etat = {"haut": False, "a": 0.0}

        def fini():
            if time.monotonic() < etat["a"]:
                return False
            if fin() and not etat["haut"]:
                return True
            etat["haut"] = not etat["haut"]
            etat["a"] = time.monotonic() + REMUE_S
            bouger(haut if etat["haut"] else bas)
            return False
        return fini

    def _danser(self, cli, b, fin):
        """Se dandine à gauche et à droite, puis revient droit."""
        if self._controle(cli) & SUR_SOCLE:
            log.info("Il est sur son socle : il ne roule pas")
            return None
        v = VITESSES[b["vitesse"]] * 0.75
        depart = cli.pose.rotation.angle_z.degrees
        etat = {"vers": 0, "limite": lambda: True}

        def partir(vers):
            angle = (cli.pose.rotation.angle_z.degrees - depart + 180) % 360 - 180
            signe = 1 if vers * DANSE_DEG > angle else -1
            etat.update(vers=vers, signe=signe, limite=self._apres(1.5))
            cli.drive_wheels(-signe * v, signe * v)

        def fini():
            angle = (cli.pose.rotation.angle_z.degrees - depart + 180) % 360 - 180
            if not etat["limite"]() and etat["signe"] * (etat["vers"] * DANSE_DEG - angle) > v * 0.1:
                return False
            if "signe" in etat and etat["vers"] == 0:
                return True
            partir(0 if "signe" in etat and fin() else -1 if etat["vers"] == 1 else 1)
            return False
        return fini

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
        if b["animation"] in SPECTACLES:
            self.session._do_anim_group(name=SPECTACLES[b["animation"]])
        else:
            self.session._do_play_command(b["animation"])
        return self._silence(cli, 40)

    def brique_attendre(self, cli, b):
        return self._apres(b["secondes"])

    def brique_sortir_socle(self, cli, b):
        self.session._retour.sortir()

    def brique_retour_socle(self, cli, b):
        self.session._retour.rentrer()

