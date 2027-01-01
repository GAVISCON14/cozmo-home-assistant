"""Les sons d'origine des animations de Cozmo.

Ses bruits sont dans des banques Wwise, déjà téléchargées avec ses animations. PyCozmo ne les
joue pas. Une étape « son » donne un numéro d'événement ; l'événement lance un tirage au sort
entre plusieurs fichiers, et chaque dossier ajoute son réglage de volume. Ici, on retrouve ce
fichier, on le décode une fois (gardé sur le disque), et on mélange tout en une seule piste.
"""
from __future__ import annotations

import logging
import os
import random
import struct
import subprocess
import tempfile
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from pycozmo import anim_encoder, audio, protocol_encoder, util

log = logging.getLogger("ha_cozmo.sons")

DEBIT, TRAME = 22050, 744
QUEUE_S = 1.5                   # un son peut finir un peu après l'animation
SON, ACTION, EVENEMENT, TIRAGE = 2, 3, 4, 5
ARRET, LANCE = 1, 4
VOLUME, HAUTEUR, BOUCLE = 0, 2, 58
WW2OGG = os.environ.get("COZMO_WW2OGG", "/usr/local/bin/ww2ogg")
LIVRE = os.environ.get("COZMO_WW2OGG_LIVRE", "/usr/local/share/ww2ogg/packed_codebooks_aoTuV_603.bin")

_PAS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
        130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166,
        1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845,
        8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
_INDICE = [-1, -1, -1, -1, 2, 4, 6, 8] * 2


def _morceaux(d, p=0):
    while p + 8 <= len(d):
        nom, taille = struct.unpack_from("<4sL", d, p)
        yield nom, p + 8, taille
        p += 8 + taille


class Banques:
    """Les objets des banques : événements, actions, tirages et sons."""

    def __init__(self, dossier: Path) -> None:
        self.objets, self.fichiers = {}, {}
        for banque in sorted(dossier.rglob("*.bnk")):
            d, index, debut = banque.read_bytes(), [], 0
            for nom, p, taille in _morceaux(d):
                if nom == b"DIDX":
                    index = [struct.unpack_from("<LLL", d, p + i) for i in range(0, taille, 12)]
                elif nom == b"DATA":
                    debut = p
                elif nom == b"HIRC":
                    q = p + 4
                    for _ in range(struct.unpack_from("<L", d, p)[0]):
                        sorte, longueur, numero = struct.unpack_from("<BLL", d, q)
                        self.objets[numero] = (sorte, d[q + 9:q + 5 + longueur])
                        q += 5 + longueur
            self.fichiers.update({i: (banque, debut + ou, taille) for i, ou, taille in index})
        # Le fichier complet passe avant le début de fichier rangé dans la banque.
        self.fichiers.update({int(f.stem): (f, 0, None) for f in dossier.rglob("*.wem") if f.stem.isdigit()})

    def actions(self, evenement):
        """[(sorte, objet visé)]"""
        sorte, d = self.objets.get(evenement & 0xFFFFFFFF, (0, b""))
        if sorte != EVENEMENT:
            return []
        suite = struct.unpack_from(f"<{struct.unpack_from('<L', d)[0]}L", d, 4)
        return [(a[1], struct.unpack_from("<L", a, 2)[0]) for s, a in (self.objets.get(i, (0, b"")) for i in suite) if s == ACTION]

    def enfants(self, numero):
        """Le contenu d'un tirage, lu par la fin : [les enfants][combien, puis (enfant, poids)]."""
        d = self.objets[numero][1]
        for n in range(1, (len(d) - 6) // 12 + 1):
            k = len(d) - 8 * n - 2
            if struct.unpack_from("<H", d, k)[0] == n and struct.unpack_from("<L", d, k - 4 * n - 4)[0] == n:
                return [struct.unpack_from("<Li", d, k + 2 + 8 * i) for i in range(n)], k - 4 * n - 4
        return [], 0

    def boucle(self, numero) -> bool:
        sorte, d = self.objets[numero]
        if sorte == SON:
            return self.reglages(numero)[1].get(BOUCLE) == 0
        liste, ou = self.enfants(numero)
        return bool(liste) and struct.unpack_from("<H", d, ou - 24)[0] == 0

    def reglages(self, numero):
        """(dossier parent, {réglage: valeur}, {réglage: (au moins, au plus)})"""
        sorte, d = self.objets[numero]
        p = (14 if sorte == SON else 0) + 1
        p += 1 + (1 + 7 * d[p] if d[p] else 0) + 1
        parent = struct.unpack_from("<L", d, p + 4)[0]
        p += 9
        n = d[p]
        fixes = dict(zip(d[p + 1:p + 1 + n], struct.unpack_from(f"<{n}f", d, p + 1 + n)))
        p += 1 + 5 * n
        n = d[p]
        hasard = {c: struct.unpack_from("<ff", d, p + 1 + n + 8 * i) for i, c in enumerate(d[p + 1:p + 1 + n])}
        return parent, fixes, hasard

    def tirer(self, numero, hasard):
        """Le fichier choisi et le chemin suivi, ou None."""
        chemin = [numero]
        while self.objets.get(chemin[-1], (0,))[0] == TIRAGE:
            liste, _ = self.enfants(chemin[-1])
            if not liste:
                return None
            chemin.append(hasard.choice(liste)[0])
        sorte, d = self.objets.get(chemin[-1], (0, b""))
        return (struct.unpack_from("<LBL", d)[2], chemin) if sorte == SON else None

    def sources(self, numero):
        """Tous les fichiers qu'un objet peut jouer."""
        sorte, d = self.objets.get(numero, (0, b""))
        if sorte == SON:
            return {struct.unpack_from("<LBL", d)[2]}
        return set().union(*(self.sources(e) for e, _ in self.enfants(numero)[0])) if sorte == TIRAGE else set()

    def volume_hauteur(self, numero, hasard):
        """Décibels et centièmes de demi-ton, additionnés du son jusqu'au dossier du haut."""
        db = cents = 0.0
        while self.objets.get(numero, (0,))[0] in (SON, TIRAGE, 6, 7, 9):
            numero, fixes, plages = self.reglages(numero)
            db += fixes.get(VOLUME, 0.0) + hasard.uniform(*plages.get(VOLUME, (0, 0)))
            cents += fixes.get(HAUTEUR, 0.0) + hasard.uniform(*plages.get(HAUTEUR, (0, 0)))
        return db, cents

    def lire(self, source) -> bytes:
        fichier, ou, taille = self.fichiers[source]
        with open(fichier, "rb") as f:
            f.seek(ou)
            return f.read() if taille is None else f.read(taille)


def _adpcm(d, voies):
    """IMA ADPCM de Wwise : par voie, des blocs de 36 octets, soit 64 échantillons. Garde la première voie."""
    b = np.frombuffer(d[:len(d) // (36 * voies) * 36 * voies], np.uint8).reshape(-1, 36 * voies)[:, :36]
    valeur = b[:, :2].copy().view("<i2")[:, 0].astype(np.int32)
    i = np.minimum(b[:, 2], 88).astype(np.int32)
    pas, saut = np.array(_PAS), np.array(_INDICE)
    sortie = np.empty((len(b), 64), np.int32)
    sortie[:, 0] = valeur
    for k in range(63):
        q = (b[:, 4 + k // 2] >> (4 * (k % 2))) & 15
        p = pas[i]
        ecart = (p >> 3) + np.where(q & 1, p >> 2, 0) + np.where(q & 2, p >> 1, 0) + np.where(q & 4, p, 0)
        valeur = np.clip(valeur + np.where(q & 8, -ecart, ecart), -32768, 32767)
        i = np.clip(i + saut[q], 0, 88)
        sortie[:, k + 1] = valeur
    return sortie.reshape(-1).astype("<i2")


def _outil(*commande, entree=None) -> bytes:
    fini = subprocess.run(["nice", "-n", "10", *map(str, commande)], input=entree, capture_output=True, timeout=30)
    if fini.returncode:
        raise RuntimeError(f"{Path(str(commande[0])).name} : {(fini.stderr or fini.stdout)[-200:].decode(errors='replace')}")
    return fini.stdout


def decoder(d: bytes):
    """Un fichier Wwise en échantillons 16 bits, une voie, 22050 Hz."""
    places = {nom: (p, taille) for nom, p, taille in _morceaux(d, 12)}
    p, (ou, taille) = places[b"fmt "][0], places[b"data"]
    code, voies, debit = struct.unpack_from("<HHL", d, p)
    vers = ("-ac", 1, "-ar", DEBIT, "-f", "s16le", "-")
    if code == 2:
        brut = _outil("ffmpeg", "-v", "error", "-f", "s16le", "-ar", debit, "-ac", 1, "-i", "-", *vers, entree=_adpcm(d[ou:ou + taille], voies).tobytes())
    elif code == 0xFFFF:
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "a.wem").write_bytes(d)
            _outil(WW2OGG, f"{t}/a.wem", "-o", f"{t}/a.ogg", "--pcb", LIVRE)
            brut = _outil("ffmpeg", "-v", "error", "-i", f"{t}/a.ogg", *vers)
    else:
        raise ValueError(f"format de son {code:#x} inconnu")
    return np.frombuffer(brut, "<i2")


@lru_cache(maxsize=1)
def banques() -> Banques:
    return Banques(util.get_cozmo_asset_dir() / "cozmo_resources" / "sound")


@lru_cache(maxsize=64)
def _son(source):
    garde = util.get_pycozmo_dir() / "sons_22050" / f"{source}.s16"
    if garde.exists():
        return np.fromfile(garde, "<i2")
    son = decoder(banques().lire(source))
    garde.parent.mkdir(parents=True, exist_ok=True)
    brouillon = garde.with_suffix(f".{threading.get_ident()}")
    brouillon.write_bytes(son.tobytes())
    brouillon.replace(garde)
    return son


@lru_cache(maxsize=1)
def _mu_law():
    return np.array([min(255, audio.u_law_encoding(s)) for s in range(-32768, 32768)], np.uint8)


def _etapes(clip):
    return sorted((k for k in clip.keyframes if isinstance(k, anim_encoder.AnimRobotAudio)), key=lambda k: k.trigger_time_ms)


def melanger(clip, duree_ms, hasard=random):
    """La piste d'une animation, en échantillons à virgule."""
    b, fin = banques(), round((duree_ms / 1000 + QUEUE_S) * DEBIT)
    piste, joues, dernier = np.zeros(fin, np.float32), [], 0
    for k in _etapes(clip):
        debut = round(k.trigger_time_ms * DEBIT / 1000)
        for evenement in _choisir(k, hasard):
            for sorte, vise in b.actions(evenement):
                if sorte == ARRET:
                    for j in joues:
                        if vise in j["chemin"]:
                            j["fin"] = min(j["fin"], debut)
                elif sorte == LANCE and (tire := b.tirer(vise, hasard)):
                    db, cents = b.volume_hauteur(tire[1][-1], hasard)
                    boucle = any(b.boucle(n) for n in tire[1])
                    try:
                        son = _son(tire[0])
                    except Exception as e:  # un son illisible ne doit pas arrêter l'animation
                        log.warning("son %s illisible : %s", tire[0], e)
                        continue
                    if abs(cents) > 1:
                        son = np.interp(np.arange(0, len(son) - 1, 2 ** (cents / 1200)), np.arange(len(son)), son)
                    if boucle and len(son):
                        reste = max(1, round(duree_ms * DEBIT / 1000) - debut)
                        son = np.tile(son, reste // len(son) + 1)[:reste]
                    joues.append({"debut": debut, "fin": fin, "son": son * (10 ** (db / 20) * k.volume), "chemin": tire[1]})
    for j in joues:
        son = j["son"][:max(0, j["fin"] - j["debut"])].astype(np.float32)
        if len(son) < len(j["son"]) and len(son):  # coupé : on baisse en douceur
            n = min(len(son), DEBIT // 50)
            son[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
        piste[j["debut"]:j["debut"] + len(son)] += son
        dernier = max(dernier, j["debut"] + len(son))
    return piste[:dernier]


def _choisir(k, hasard):
    """Un seul des événements proposés, selon leurs chances (parfois aucun)."""
    tirage = hasard.random()
    for evenement, chance in zip(k.audio_event_ids, list(k.probabilities) or [1.0]):
        tirage -= chance
        if tirage < 0:
            return [evenement]
    return []


def paquets(clip, duree_ms, hasard=random):
    """Le son d'une animation, un paquet par trame, ou None quand il n'y a rien à entendre."""
    if not _etapes(clip) or not banques().objets:
        return []
    piste = np.clip(melanger(clip, duree_ms, hasard), -32768, 32767).astype(np.int32)
    piste = np.pad(piste, (0, -len(piste) % TRAME)).reshape(-1, TRAME)
    code = _mu_law()[piste + 32768]
    return [protocol_encoder.OutputAudio(samples=bytes(c)) if np.abs(p).max() > 8 else None for p, c in zip(piste, code)]


def _tout_preparer(attente) -> None:
    """Décode à l'avance les sons des spectacles du panneau, sans se presser."""
    try:
        time.sleep(attente)
        from pycozmo import anim

        from .numeros import SPECTACLES

        racine = util.get_cozmo_asset_dir()
        if not (racine / "cozmo_resources" / "sound").is_dir():
            return
        groupes, fiches = anim.load_animation_groups(str(racine)), anim_encoder.get_clip_metadata(str(util.get_cozmo_anim_dir()))
        noms = {m.name for g in SPECTACLES.values() if g in groupes for m in groupes[g].members}
        clips = [c for f in sorted({fiches[n].fspec for n in noms if n in fiches}) for c in anim_encoder.AnimClips.from_fb_file(f).clips if c.name in noms]
        b = banques()
        sources = {s for c in clips for k in _etapes(c) for e in k.audio_event_ids for sorte, v in b.actions(e) if sorte == LANCE for s in b.sources(v)}
        rates = 0
        for s in sorted(sources):
            try:
                _son(s)
            except Exception as e:
                rates += 1
                log.warning("son %s illisible : %s", s, e)
            time.sleep(0.02)
        log.info("Sons des animations prêts : %d, illisibles : %d", len(sources) - rates, rates)
    except Exception:
        log.exception("sons des animations indisponibles")


def preparer(attente=30.0) -> None:
    threading.Thread(target=_tout_preparer, args=(attente,), name="sons", daemon=True).start()
