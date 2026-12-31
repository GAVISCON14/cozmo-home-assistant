"""Repère l'étiquette du socle (une batterie avec un éclair) dans l'image de Cozmo.

PyCozmo ne sait pas le faire : dans l'application d'origine, c'était le téléphone.
L'étiquette claire est cherchée sur le socle noir, comparée au dessin attendu, puis
sa position est calculée à partir de ses quatre coins.
"""
from __future__ import annotations

import math
import os
from typing import NamedTuple, Optional

import cv2
import numpy as np

LARGEUR_MM = float(os.environ.get("COZMO_LARGEUR_ETIQUETTE") or 30.0)
RAPPORT = 1.32                 # largeur / hauteur
FOCALE = 289.0                 # en pixels, pour 320 x 240 et 58 degrés de champ
ZOOM = 4
L, H = 132, 100                # taille du dessin de référence
RESSEMBLANCE_MIN = 0.72
LARGEUR_MIN_PX = 11
CAMERA_DEG = -4.0              # la caméra regarde un peu plus bas que la tête
SOCLE_MM = 85.0                # largeur du socle noir
AVANT_MM = 78.0                # de l'étiquette à la partie la plus large du socle


class Vue(NamedTuple):
    """Étiquette vue par la caméra. Distances en mm, angles en degrés."""

    distance: float      # tout droit devant la caméra
    cote: float          # positif si l'étiquette est à gauche
    lacet: float         # 0 : bien en face ; positif si la caméra est à droite de l'axe du socle
    largeur_px: float
    ressemblance: float

    @property
    def cap(self) -> float:
        """Angle à tourner, positif vers la gauche, pour viser l'étiquette."""
        return math.degrees(math.atan2(self.cote, self.distance))


def _dessin() -> np.ndarray:
    k = 8
    im = np.full((H * k, L * k), 255, np.uint8)

    def rond(x0, y0, x1, y1, r, gris):
        x0, x1 = int(x0 * L * k), int(x1 * L * k)
        y0, y1 = int(y0 * H * k), int(y1 * H * k)
        r = int(r * H * k)
        cv2.rectangle(im, (x0 + r, y0), (x1 - r, y1), gris, -1)
        cv2.rectangle(im, (x0, y0 + r), (x1, y1 - r), gris, -1)
        for x in (x0 + r, x1 - r):
            for y in (y0 + r, y1 - r):
                cv2.circle(im, (x, y), r, gris, -1)

    rond(0.057, 0.065, 0.922, 0.917, 0.17, 0)
    rond(0.142, 0.147, 0.839, 0.832, 0.09, 255)
    rond(0.254, 0.322, 0.668, 0.657, 0.07, 0)
    rond(0.312, 0.402, 0.606, 0.577, 0.0, 255)
    rond(0.688, 0.387, 0.729, 0.600, 0.0, 0)
    eclair = [(0.379, 0.400), (0.449, 0.400), (0.532, 0.512), (0.464, 0.512), (0.527, 0.578),
              (0.455, 0.578), (0.379, 0.467), (0.445, 0.467)]
    cv2.fillPoly(im, [np.int32([(x * L * k, y * H * k) for x, y in eclair])], 0)
    return cv2.resize(im, (L, H), interpolation=cv2.INTER_AREA)


DESSIN = _dessin()
COINS = np.float32([[0, 0], [L, 0], [L, H], [0, H]])


def _ordonner(q: np.ndarray) -> np.ndarray:
    """Coins : haut gauche, haut droit, bas droit, bas gauche. Cozmo n'est jamais penché de côté."""
    q = q[np.argsort(q[:, 1])]
    haut, bas = q[:2], q[2:]
    haut, bas = haut[np.argsort(haut[:, 0])], bas[np.argsort(bas[:, 0])]
    return np.float32([haut[0], haut[1], bas[1], bas[0]])


def _ressemblance(gris: np.ndarray, coins: np.ndarray, largeur: float) -> float:
    m = cv2.getPerspectiveTransform(coins, COINS)
    vu = cv2.warpPerspective(gris, m, (L, H), flags=cv2.INTER_LINEAR)
    # Même flou que la caméra : de loin, les détails du dessin disparaissent.
    ref = cv2.GaussianBlur(DESSIN, (0, 0), max(0.6, 0.45 * L / largeur))
    vu = cv2.GaussianBlur(vu, (0, 0), 1.0)
    return float(cv2.matchTemplate(vu, ref, cv2.TM_CCOEFF_NORMED)[0, 0])


def _affiner(contour: np.ndarray, coins: np.ndarray) -> np.ndarray:
    """Coins au croisement des bords, plus précis que les sommets du contour."""
    pts = contour.reshape(-1, 2).astype(np.float32)
    droites = []
    for i in range(4):
        a, b = coins[i], coins[(i + 1) % 4]
        d = b - a
        n = float(np.hypot(*d))
        t = ((pts - a) @ d) / (n * n)
        e = np.abs((pts - a) @ np.float32([-d[1], d[0]])) / n
        bons = pts[(t > 0.15) & (t < 0.85) & (e < max(2.5, 0.05 * n))]
        if len(bons) < 5:
            return coins
        vx, vy, x, y = cv2.fitLine(bons, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        droites.append(np.cross((x, y, 1.0), (x + vx, y + vy, 1.0)))
    res = []
    for i in range(4):
        p = np.cross(droites[i - 1], droites[i])
        if abs(p[2]) < 1e-9:
            return coins
        res.append(p[:2] / p[2])
    res = np.float32(res)
    return res if np.abs(res - coins).max() < 4 * ZOOM else coins


def _caler(gris: np.ndarray, coins: np.ndarray, largeur: float) -> np.ndarray:
    """Cale le dessin sur l'image entière de l'étiquette : précis au dixième de pixel."""
    # Avec une marge noire autour, le bord de l'étiquette compte aussi.
    bord = 10
    ref = cv2.copyMakeBorder(DESSIN, bord, bord, bord, bord, cv2.BORDER_CONSTANT, value=30)
    ref = cv2.GaussianBlur(ref, (0, 0), max(0.6, 0.45 * L / largeur))
    depart = cv2.getPerspectiveTransform(COINS + bord, coins).astype(np.float32)
    try:
        _, m = cv2.findTransformECC(
            ref, gris, depart, cv2.MOTION_HOMOGRAPHY,
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 1e-5), None, 5)
    except cv2.error:
        return coins
    res = cv2.perspectiveTransform((COINS + bord).reshape(-1, 1, 2), m).reshape(4, 2)
    return res if np.abs(res - coins).max() < 0.25 * largeur * ZOOM else coins


def _bord_socle(gris: np.ndarray, coins: np.ndarray, f: float, distance: float, cote: float) -> Optional[float]:
    """Angle du socle d'après l'avant du socle noir, posé devant l'étiquette ; None s'il se voit mal.

    Vu de travers, l'avant du socle se décale par rapport à l'étiquette. C'est plus sûr que
    la forme de l'étiquette, qui ne change presque pas pour quelques degrés.
    """
    h, w = gris.shape
    larg = float(np.hypot(*(coins[1] - coins[0])))
    bas = float(coins[2:, 1].mean())
    milieu = float(coins[:, 0].mean())
    proche = distance - AVANT_MM
    if proche < 40:
        return None
    attendu = SOCLE_MM * f / proche
    y0, y1 = int(bas + 0.15 * larg), int(min(h - 2, bas + 2.6 * larg))
    if y1 - y0 < 6:
        return None
    flou = cv2.GaussianBlur(gris, (0, 0), 1.0)
    sombre = float(np.percentile(flou[y0:y0 + max(3, int(0.3 * larg)), int(milieu - larg / 2):int(milieu + larg / 2)], 30))
    x0, x1 = int(max(0, milieu - attendu)), int(min(w, milieu + attendu))
    clair = float(np.percentile(flou[y0:y1, x0:x1], 80))
    if clair - sombre < 25:
        return None
    noir = (flou[y0:y1] < (clair + sombre) / 2).astype(np.uint8)
    n = max(3, int(0.25 * larg)) | 1
    noir = cv2.morphologyEx(noir, cv2.MORPH_CLOSE, np.ones((n, n), np.uint8))
    bouts = []
    for ligne in noir:
        g = d = int(milieu)
        if not ligne[g]:
            continue
        while g > 0 and ligne[g - 1]:
            g -= 1
        while d < w - 1 and ligne[d + 1]:
            d += 1
        if g > 0 and d < w - 1 and 0.8 * attendu < d - g < 1.2 * attendu:
            bouts.append((d - g, (g + d) / 2))
    if len(bouts) < 3:
        return None
    bouts.sort(reverse=True)
    centre = float(np.median([c for _, c in bouts[:5]]))
    cote_avant = -(centre + 0.5 - w / 2) * proche / f
    ecart = (cote_avant - cote) / AVANT_MM
    return math.degrees(math.asin(ecart)) if abs(ecart) < 0.6 else None


def _poser(gris: np.ndarray, coins: np.ndarray, tete: float, ressemblance: float) -> Optional[Vue]:
    h, w = gris.shape
    f = FOCALE * w / 320.0
    k = np.float64([[f, 0, w / 2 - 0.5], [0, f, h / 2 - 0.5], [0, 0, 1]])
    lx, ly = LARGEUR_MM / 2, LARGEUR_MM / RAPPORT / 2
    objet = np.float64([[-lx, -ly, 0], [lx, -ly, 0], [lx, ly, 0], [-lx, ly, 0]])
    _, rots, trans, erreurs = cv2.solvePnPGeneric(objet, coins.astype(np.float64), k, None, flags=cv2.SOLVEPNP_IPPE)
    a = math.radians(tete + CAMERA_DEG)
    # Caméra penchée : on remet les axes à l'horizontale.
    droit = np.float64([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    choix = []
    for rot, t, err in zip(rots, trans, erreurs.ravel()):
        n = droit @ cv2.Rodrigues(rot)[0] @ np.float64([0, 0, 1])
        p = droit @ t.ravel()
        if p[2] > 0 and n[2] > 0:
            choix.append((float(err), math.degrees(math.atan2(n[0], n[2])), p))
    if not choix:
        return None
    _, lacet, p = min(choix, key=lambda c: c[0])
    distance, cote = float(p[2]), float(-p[0])
    bord = _bord_socle(gris, coins, f, distance, cote)
    if bord is not None and abs(bord) < 25 and min(abs(c[1] - bord) for c in choix) < 15:
        lacet = bord
    return Vue(distance, cote, lacet, float(np.hypot(*(coins[1] - coins[0]))), ressemblance)


def reperer(image, tete: float = 0.0) -> Optional[Vue]:
    """Cherche l'étiquette dans une image grise ou en couleur ; None si elle n'y est pas."""
    gris = np.asarray(image)
    if gris.ndim == 3:
        gris = cv2.cvtColor(gris, cv2.COLOR_RGB2GRAY)
    grand = cv2.resize(gris, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC)
    mieux = None
    for seuil in (60, 85, 110, 140, 170, 200):
        _, noir = cv2.threshold(grand, seuil, 255, cv2.THRESH_BINARY)
        contours, arbre = cv2.findContours(noir, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        for i, c in enumerate(contours):
            if arbre[0][i][3] != -1 or arbre[0][i][2] == -1:
                continue  # il faut une tache claire avec du noir dedans
            x, y, w, h = cv2.boundingRect(c)
            if w < LARGEUR_MIN_PX * ZOOM or w > grand.shape[1] * 0.9 or not 0.5 < w / h < 2.2:
                continue
            if x <= 2 or y <= 2 or x + w >= grand.shape[1] - 2 or y + h >= grand.shape[0] - 2:
                continue
            coque = cv2.convexHull(c)
            if cv2.contourArea(c) < 0.85 * cv2.contourArea(coque):
                continue
            quad = None
            for eps in (0.03, 0.05, 0.08):
                q = cv2.approxPolyDP(coque, eps * cv2.arcLength(coque, True), True)
                if len(q) == 4:
                    quad = _ordonner(q.reshape(4, 2).astype(np.float32))
                    break
            if quad is None or not cv2.isContourConvex(quad.astype(np.int32)):
                continue
            quad = _affiner(c, quad)
            if _ressemblance(grand, quad, w / ZOOM) < 0.45:
                continue
            quad = _caler(grand, quad, w / ZOOM)
            note = _ressemblance(grand, quad, w / ZOOM)
            if note >= RESSEMBLANCE_MIN and (mieux is None or note > mieux[0]):
                mieux = (note, quad)
    if mieux is None:
        return None
    coins = (mieux[1] + 0.5) / ZOOM - 0.5
    return _poser(gris, coins, tete, mieux[0])


def soupcons(image) -> list:
    """Petites taches claires sur fond noir, trop loin pour être reconnues : [(cap, distance)].

    Ce n'est qu'une piste à vérifier de plus près. Cap positif vers la gauche.
    """
    gris = np.asarray(image)
    if gris.ndim == 3:
        gris = cv2.cvtColor(gris, cv2.COLOR_RGB2GRAY)
    h, w = gris.shape
    f = FOCALE * w / 320.0
    grand = cv2.resize(gris, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC)
    trouves = {}
    for seuil in (85, 110, 140, 170):
        _, noir = cv2.threshold(grand, seuil, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(noir, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            x, y, lw, lh = (v / ZOOM for v in cv2.boundingRect(c))
            if not (6 <= lw <= 26 and 0.6 < lw / lh < 1.9):
                continue
            if cv2.contourArea(c) < 0.7 * lw * lh * ZOOM * ZOOM:
                continue
            # Le socle noir dépasse des deux côtés et dessous, puis le sol est plus clair.
            m = max(2, int(0.35 * lw))
            xi, yi, xf, yf = int(x), int(y), int(x + lw + 1), int(y + lh + 1)
            if xi - m - 1 < 0 or xf + m + 1 >= w or yf + int(2.5 * lw) >= h:
                continue
            tache = float(np.median(gris[yi:yf, xi:xf]))
            autour = max(float(np.median(z)) for z in (
                gris[yi:yf, xi - m - 1:xi - 1], gris[yi:yf, xf + 1:xf + m + 1], gris[yf + 1:yf + m + 1, xi:xf]))
            sol = float(np.percentile(gris[yf + int(1.2 * lw):yf + int(2.5 * lw), xi:xf], 70))
            if tache - autour < 55 or autour > 0.45 * tache or sol < 1.4 * autour:
                continue
            cap = -math.degrees(math.atan2(x + lw / 2 - w / 2, f))
            note = (tache - autour, cap, LARGEUR_MM * f / lw)
            cle = round(cap / 3)
            if note > trouves.get(cle, (0,)):
                trouves[cle] = note
    return [(cap, distance) for _, cap, distance in sorted(trouves.values(), reverse=True)]
