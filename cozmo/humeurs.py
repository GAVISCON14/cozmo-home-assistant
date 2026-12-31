"""Ce que fait Cozmo quand il s'ennuie : seize humeurs, avec leurs gestes, leurs dessins et leurs phrases,
et dix petits mouvements de tête et de bras, pendant que l'heure ou la météo reste affichée.

Un geste est (sorte, valeur, secondes avant le suivant). Le bras reste bas, pour ne pas faire basculer
Cozmo sur son socle, et ses roues ne bougent jamais. « parole » marque le moment où il parle, s'il parle.
Les dessins sont en 128 x 64 ; une ligne sur deux s'affiche, donc les traits sont épais.
À la construction de l'application, `apercus` en fait les petites images animées du panneau.
"""
from __future__ import annotations

import math
import random
from types import SimpleNamespace

from PIL import Image, ImageDraw

LARGEUR, HAUTEUR = 128, 64
BRAS_BAS = 32.0
PAROLE = ("parole", None, 0.3)


def _tapoter(fois, haut=48.0, pause=0.28):
    return [e for _ in range(fois) for e in (("bras", haut, pause), ("bras", BRAS_BAS, pause))]


def _balancer(fois, a=24, b=10, pause=0.5):
    return [e for _ in range(fois) for e in (("tete", a, pause), ("tete", b, pause))]


# nom : (titre, gestes, phrases)
HUMEURS = {
    "soupir": ("Il soupire", [
        ("visage", "boredom", 1.0), ("tete", 25, 1.2), PAROLE, ("tete", -15, 0.8), ("texte", "Pff...", 2.2), ("regard", (0, 18), 1.5)],
        ["Pff... Qu'est-ce que je m'ennuie !", "C'est long, une journée sur un socle."]),
    "yeux_au_ciel": ("Il lève les yeux au ciel", [
        ("visage", "skepticism", 0.6), PAROLE, ("regard", (-24, 0), 0.4), ("regard", (-16, -20), 0.4), ("regard", (0, -22), 0.5),
        ("regard", (16, -20), 0.4), ("regard", (24, 0), 0.4), ("regard", (0, 0), 1.0)],
        ["Non mais vraiment...", "Et on m'appelle un robot de compagnie !"]),
    "impatient": ("Il s'impatiente", [
        ("visage", "annoyance", 0.8), PAROLE, *_tapoter(5), ("regard", (24, 0), 0.8), ("regard", (-24, 0), 0.8), *_tapoter(3)],
        ["Bon, on fait quelque chose ?", "J'attends, moi !"]),
    "faux_dodo": ("Il s'endort", [
        ("visage", "tiredness", 1.2), ("tete", 0, 0.8), ("tete", -8, 0.8), ("tete", -18, 0.8), ("visage", "asleep", 2.5), ("texte", "Zzz...", 2.5),
        ("visage", "surprise", 0.0), ("tete", 30, 0.5), PAROLE, ("attendre", None, 0.8), ("regard", (-24, 0), 0.6), ("regard", (24, 0), 0.8)],
        ["Hein ? Quoi ? Je ne dormais pas !", "Oh, j'ai rêvé que j'avais des jambes."]),
    "ca_suffit": ("Il râle", [
        ("visage", "anger", 0.6), ("tete", 20, 0.4), PAROLE, *_tapoter(3, 58.0, 0.35), ("texte", "Grrr !", 1.8), ("visage", "annoyance", 1.0)],
        ["Ça suffit ! Je veux jouer !", "Personne ne s'occupe de moi, ici."]),
    "gymnastique": ("Il fait du sport", [
        ("visage", "happiness", 0.4), PAROLE,
        *[e for _ in range(3) for e in (("bras", 55.0, 0.0), ("tete", 25, 0.6), ("bras", BRAS_BAS, 0.0), ("tete", -5, 0.6))]],
        ["Et un, et deux, et trois !", "Il faut bien garder la forme."]),
    "il_y_a_quelqu_un": ("Il cherche quelqu'un", [
        ("visage", "confusion", 0.6), ("tete", 35, 0.6), PAROLE, ("regard", (-24, 0), 1.0), ("regard", (24, 0), 1.0), ("texte", "Il y a quelqu'un ?", 4.5),
        ("visage", "disappointment", 0.4), ("tete", -12, 1.5)],
        ["Il y a quelqu'un ?", "Ohé ! Je suis tout seul ?"]),
    "je_m_ennuie": ("Il s'ennuie", [
        ("visage", "boredom", 0.8), PAROLE, ("texte", "Je m'ennuie...", 3.5), ("tete", -15, 1.0), *_tapoter(2)],
        ["Je m'ennuie, je m'ennuie, je m'ennuie...", "Tu fais quoi, toi ?"]),
    "idee": ("Il a une idée", [
        ("visage", "neutral", 0.3), ("regard", (0, -22), 1.2), ("dessin", "ampoule", 2.0), ("tete", 30, 0.3), PAROLE, ("visage", "excitement", 0.8),
        ("texte", "On joue ?", 2.5), ("bras", 55.0, 0.5), ("bras", BRAS_BAS, 0.3)],
        ["J'ai une idée ! On joue ?", "Et si on faisait une bêtise ?"]),
    "moutons": ("Il compte les moutons", [
        ("visage", "tiredness", 1.2), PAROLE, ("dessin", "moutons", 7.5), ("visage", "asleep", 2.0)],
        ["Un mouton. Deux moutons. Trois moutons.", "Encore un mouton, et je dors."]),
    "partie": ("Il joue tout seul", [
        ("visage", "excitement", 0.8), PAROLE, ("dessin", "partie", 8.0), ("visage", "happiness", 0.3), *_tapoter(2)],
        ["Je gagne toujours, contre moi !", "Une petite partie, moi contre moi."]),
    "mouche": ("Il suit une mouche", [
        ("visage", "surprise", 0.8), PAROLE, ("dessin", "mouche", 8.0), ("visage", "annoyance", 0.6), *_tapoter(1, 58.0, 0.3)],
        ["Oh, une mouche !", "Reviens ici, toi !"]),
    "chanson": ("Il chantonne", [
        ("visage", "happiness", 0.6), PAROLE, ("dessin", "musique", 0.0), *_balancer(5), ("dessin", "", 0.0), ("visage", "neutral", 0.8)],
        ["La la la, la la lère !", "Je chante mieux que l'enceinte, non ?"]),
    "tendre": ("Il est tendre", [
        ("visage", "pleading", 1.0), PAROLE, ("dessin", "coeur", 3.6), ("visage", "happiness", 1.0), ("tete", 26, 1.0)],
        ["Je t'aime bien, tu sais.", "C'est toi, mon humain préféré."]),
    "malheureux": ("Il fait le malheureux", [
        ("visage", "sadness", 1.0), ("tete", -10, 0.6), PAROLE, ("regard", (0, 16), 1.6), ("texte", "Snif...", 2.2), ("visage", "pleading", 2.0), ("tete", 25, 1.2)],
        ["Tu m'as oublié ?", "Snif. Un petit câlin ?"]),
    "coquin": ("Il prépare une bêtise", [
        ("visage", "suspicion", 0.8), ("regard", (-24, 0), 0.8), ("regard", (24, 0), 0.8), PAROLE, ("texte", "Hé hé hé...", 2.2), *_tapoter(2),
        ("visage", "happiness", 1.2)],
        ["Hé hé hé... J'ai un plan.", "Je n'ai rien fait. Enfin, pas encore."]),
}


# Petits mouvements : le bras reste sous 60 mm, la tête entre -20 et 40 degrés.
MOUVEMENTS = {
    "oui": ("Il fait oui", [e for _ in range(3) for e in (("tete", 32, 0.35), ("tete", 6, 0.35))]),
    "ciel": ("Il regarde en l'air", [("tete", 40, 2.6), ("tete", 26, 0.6), ("tete", 40, 1.4)]),
    "par_terre": ("Il regarde par terre", [("tete", -20, 2.4), ("tete", -8, 0.6), ("tete", -20, 1.2)]),
    "pique_du_nez": ("Il pique du nez", [("tete", 6, 1.0), ("tete", -6, 1.0), ("tete", -20, 1.4), ("tete", 30, 0.8)]),
    "coucou": ("Il fait coucou", [e for _ in range(4) for e in (("bras", 58.0, 0.45), ("bras", BRAS_BAS, 0.45))]),
    "tapote": ("Il tapote du bras", _tapoter(6, 44.0, 0.25)),
    "etire": ("Il s'étire", [("bras", 45.0, 0.5), ("tete", 28, 0.5), ("bras", 58.0, 0.2), ("tete", 40, 2.2), ("bras", BRAS_BAS, 0.6)]),
    "mesure": ("Il bat la mesure", [e for _ in range(4) for e in (("bras", 52.0, 0.0), ("tete", 8, 0.45), ("bras", BRAS_BAS, 0.0), ("tete", 26, 0.45))]),
    "epaules": ("Il hausse les épaules", [("bras", 56.0, 0.0), ("tete", 34, 0.9), ("bras", BRAS_BAS, 0.0), ("tete", 12, 0.7)]),
    "sursaut": ("Il sursaute", [("tete", 38, 0.0), ("bras", 56.0, 0.9), ("bras", BRAS_BAS, 0.5), ("tete", 0, 1.0), ("tete", 24, 0.6)]),
}


# --- Les dessins : (crayon, secondes depuis le début) ---

def _mouton(d, x, y, pas):
    for cx, cy in ((-9, 0), (0, -4), (9, 0), (0, 3)):
        d.ellipse([x + cx - 8, y + cy - 8, x + cx + 8, y + cy + 8], fill=1)
    d.ellipse([x + 13, y - 10, x + 25, y + 3], fill=1)
    d.rectangle([x + 19, y - 6, x + 20, y - 3], fill=0)
    for i, p in enumerate((-9, -3, 4, 10)):
        d.line([x + p, y + 8, x + p + (2 if (i + pas) % 2 else -2), y + 17], fill=1, width=3)


def _moutons(d, t):
    from .ecran import _police

    tour, x = int(t / 2.5), (t % 2.5) / 2.5
    d.rectangle([60, 40, 63, 62], fill=1)
    d.rectangle([76, 40, 79, 62], fill=1)
    d.rectangle([54, 46, 85, 49], fill=1)
    haut = math.sin(math.pi * min(1, max(0, (x - 0.25) / 0.5))) * 26
    _mouton(d, round(-24 + x * 176), round(46 - haut), int(t * 6))
    d.text((5, 1), str(tour + 1), font=_police(22), fill=1)


def _rebond(v, taille):
    v %= 2 * taille
    return v if v <= taille else 2 * taille - v


def _partie(d, t):
    x, y = 14 + _rebond(t * 62, 100), 6 + _rebond(9 + t * 37, 52)
    for cote, bord in ((0, 4), (1, 119)):
        # Chaque raquette suit la balle quand elle vient vers elle.
        proche = max(0.0, 1 - abs(x - bord) / 90)
        centre = 32 + (y - 32) * proche
        d.rectangle([bord, centre - 9, bord + 4, centre + 9], fill=1)
    d.rectangle([x - 3, y - 3, x + 3, y + 3], fill=1)
    for h in range(2, 64, 12):
        d.rectangle([63, h, 65, h + 5], fill=1)


def _mouche(d, t):
    x, y = 64 + 54 * math.sin(t * 1.5) + 5 * math.sin(t * 9), 28 + 20 * math.sin(t * 2.3) + 5 * math.cos(t * 11)
    dx, dy = (x - 64) * 0.2, (y - 32) * 0.35
    for cx in (40, 88):
        d.rounded_rectangle([cx - 14 + dx, 18 + dy, cx + 14 + dx, 46 + dy], 8, fill=1)
    d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=0)  # un bord noir la détache de ses yeux
    d.ellipse([x - 4, y - 3, x + 4, y + 4], fill=1)
    aile = 6 if int(t * 16) % 2 else 2
    d.line([x - 1, y - 2, x - 6, y - 2 - aile], fill=1, width=3)
    d.line([x + 1, y - 2, x + 6, y - 2 - aile], fill=1, width=3)


def _musique(d, t):
    for cx in (44, 84):  # les yeux fermés, contents
        d.arc([cx - 14, 30, cx + 14, 58], 200, 340, fill=1, width=5)
    for i in range(4):
        x = (t * 24 + i * 38) % 152 - 12
        y = 20 + 6 * math.sin(t * 3 + i * 2)
        if x < 128:
            d.ellipse([x - 5, y - 3, x + 3, y + 4], fill=1)
            d.line([x + 2, y, x + 2, y - 16], fill=1, width=3)
            d.line([x + 2, y - 15, x + 9, y - 11], fill=1, width=4)


def _coeur(d, t):
    bat = 1 + 0.16 * max(0.0, math.sin(t * 7)) * (1 if (t % 1.8) < 0.95 else 0.2)
    points = []
    for i in range(60):
        a = 2 * math.pi * i / 60
        points.append((64 + 1.55 * bat * 16 * math.sin(a) ** 3,
                       30 - 1.55 * bat * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
    d.polygon(points, fill=1)


def _ampoule(d, t):
    d.ellipse([46, 6, 82, 42], fill=1 if t > 0.35 and not 0.5 < t < 0.65 else 0, outline=1, width=4)
    d.rectangle([56, 40, 72, 46], fill=1)
    d.rectangle([56, 50, 72, 53], fill=1)
    d.rectangle([60, 56, 68, 59], fill=1)
    if t > 0.65:
        for a in range(-200, 21, 44):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            d.line([64 + c * 24, 24 + s * 24, 64 + c * 34, 24 + s * 34], fill=1, width=4)


DESSINS = {"moutons": _moutons, "partie": _partie, "mouche": _mouche, "musique": _musique, "coeur": _coeur, "ampoule": _ampoule}


def dessiner(nom, t):
    im = Image.new("1", (LARGEUR, HAUTEUR))
    DESSINS[nom](ImageDraw.Draw(im), t)
    return im


# --- Aperçus du panneau ---

PAS_S = 0.1


class _Film:
    """L'écran de Cozmo sans Cozmo : les mêmes images, avec une horloge à la main."""

    def __init__(self) -> None:
        from .ecran import Ecran

        self.t, self.dessin, self.tete, self.vise = 0.0, None, 18.0, 18.0
        self.ecran = Ecran(horloge=lambda: self.t, hasard=random.Random(4))
        self.ecran.veille = self
        self.ecran._change = self.ecran._cligne_a = -10.0
        self.ecran._cligne_suivant = 3.0
        self.images, self.derniere = [], Image.new("1", (LARGEUR, HAUTEUR))
        self.r, self.parle_a = {"bouche": "parle"}, -10.0
        self.ecran._ctl = SimpleNamespace(playing_audio=False, trame_son=None)

    def image(self):
        if not self.dessin:
            return None
        nom, debut = self.dessin
        return (nom, self.t), dessiner(nom, self.t - debut)

    def avancer(self, secondes) -> None:
        fin = self.t + secondes
        while self.t < fin - 1e-6:
            depuis = self.t - self.parle_a
            self.ecran._ctl.playing_audio = 0 <= depuis < 1.8
            force = 0.62 * abs(math.sin(depuis * 9.5)) ** 0.5 * (0.7 + 0.3 * math.sin(depuis * 4))
            self.ecran._ctl.trame_son = SimpleNamespace(samples=bytes([1 + int(127 * force)]) * 8)
            self.derniere = self.ecran.image(self.t) or self.derniere
            self.tete += max(-6.0, min(6.0, self.vise - self.tete))
            # Sa tête qui monte ou descend se voit comme un écran qui glisse.
            vue = Image.new("1", (LARGEUR, HAUTEUR))
            vue.paste(self.derniere, (0, round((18 - self.tete) * 0.35)))
            grande = Image.new("P", (LARGEUR * 2, HAUTEUR * 2))
            grande.putpalette([5, 10, 16, 127, 230, 255] + [0] * 762)
            grande.paste(1, mask=vue.resize(grande.size, Image.NEAREST))
            for y in range(2, HAUTEUR * 2, 4):
                grande.paste(0, (0, y, LARGEUR * 2, y + 2))
            self.images.append(grande)
            self.t += PAS_S


def _profil(tete, bras):
    """Cozmo de côté, pour montrer un mouvement."""
    k = 3
    im = Image.new("RGB", (256 * k, 176 * k), (5, 10, 16))
    d = ImageDraw.Draw(im)
    blanc, gris, sombre, rouge = (236, 240, 243), (150, 160, 170), (62, 70, 80), (214, 69, 56)

    def forme(points, couleur):
        d.polygon([(x * k, y * k) for x, y in points], fill=couleur)

    def rond(x, y, r, couleur):
        d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=couleur)

    d.rectangle([0, 164 * k, 256 * k, 176 * k], fill=(31, 46, 59))
    d.rounded_rectangle([58 * k, 124 * k, 184 * k, 164 * k], 20 * k, fill=sombre)
    for x in (80, 121, 162):
        rond(x, 144, 11, gris)
    forme([(62, 74), (142, 80), (176, 112), (176, 128), (62, 128)], blanc)
    forme([(62, 74), (142, 80), (150, 88), (62, 84)], rouge)
    # La tête tourne autour du cou.
    a, cx, cy = math.radians(-tete), 146, 78
    tourne = lambda x, y: (cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a))  # noqa: E731
    forme([tourne(*p) for p in ((-22, -38), (24, -44), (44, -34), (46, 14), (34, 22), (-14, 18))], blanc)
    forme([tourne(*p) for p in ((36, -30), (45, -30), (46, 8), (37, 8))], (35, 39, 45))
    forme([tourne(*p) for p in ((43, -22), (48, -22), (48, 0), (43, 0))], (127, 230, 255))
    # Le bras part de l'arrière, sa fourche reste verticale.
    b = math.radians(8 - (bras - BRAS_BAS) * 1.35)
    x, y = 84 + 116 * math.cos(b), 112 + 116 * math.sin(b)
    for h in (-7, 7):
        d.line([84 * k, (112 + h) * k, x * k, (y + h) * k], fill=gris, width=6 * k)
    rond(84, 112, 9, sombre)
    d.rounded_rectangle([(x - 5) * k, (y - 18) * k, (x + 7) * k, (y + 22) * k], 3 * k, fill=rouge)
    return im.resize((256, 176), Image.LANCZOS).quantize(32)


def _film_mouvement(gestes) -> list:
    tete, bras, vise = 18.0, BRAS_BAS, {"tete": 18.0, "bras": BRAS_BAS}
    images = []
    for sorte, valeur, duree in [("tete", 18, 0.5), *gestes, ("tete", 18, 0.0), ("bras", BRAS_BAS, 0.9)]:
        vise[sorte] = float(valeur)
        for _ in range(round(duree / 0.08)):
            tete += max(-11.0, min(11.0, vise["tete"] - tete))
            bras += max(-8.0, min(8.0, vise["bras"] - bras))
            images.append(_profil(tete, bras))
    return images


def _enregistrer(images, chemin, pas) -> None:
    images[0].save(chemin, save_all=True, append_images=images[1:], duration=round(pas * 1000), loop=0, optimize=False)


def apercus(dossier) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, (_, gestes) in MOUVEMENTS.items():
        _enregistrer(_film_mouvement(gestes), dossier / f"m_{nom}.gif", 0.08)
    for choix in ("jamais", "parle", "toujours"):
        f = _Film()
        f.r["bouche"] = choix
        f.avancer(1.2)
        for visage in ("happiness", "neutral", "anger"):
            f.ecran.visage(visage)
            f.parle_a = f.t + 0.2
            f.avancer(3.0)
        _enregistrer(f.images, dossier / f"bouche_{choix}.gif", PAS_S)
    for nom, (_, gestes, _) in HUMEURS.items():
        f = _Film()
        for sorte, valeur, duree in gestes:
            if sorte == "visage":
                f.ecran.visage(valeur)
            elif sorte == "regard":
                f.ecran.regarder(*valeur, duree + 0.3)
            elif sorte == "texte":
                f.ecran.ecrire(valeur, duree)
            elif sorte == "tete":
                f.vise = float(valeur)
            elif sorte == "parole":
                f.parle_a = f.t
            elif sorte == "dessin":
                f.dessin = (valeur, f.t) if valeur else None
            f.avancer(duree)
            if sorte == "dessin" and duree:
                f.dessin = None
        _enregistrer(f.images, dossier / f"{nom}.gif", PAS_S)
