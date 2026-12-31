"""Retour de Cozmo à son socle, de mémoire puis à la caméra.

Cozmo retient sa position tant qu'il est posé sur le socle. Pour rentrer, il revient
devant, cherche l'étiquette du socle avec sa caméra (etiquette.py), corrige sa position,
fait demi-tour, puis recule jusqu'aux contacts. S'il a été soulevé ou si la connexion a
été coupée, il a oublié où est le socle : il tourne sur lui-même pour trouver l'étiquette.

Méthode et mesures reprises du projet SmartCozmo (Apache-2.0) :
https://github.com/sun4git/SmartCozmo/blob/main/docs/return-to-charger.md
"""
import logging
import math
import os
import statistics
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import etiquette

log = logging.getLogger("retour_socle")

SOULEVE, TOMBE, SUR_SOCLE, VIDE, ROUES = 0x8, 0x20, 0x1000, 0x4000, 0x8000

DEVANT_MM = 200.0         # point d'arrêt devant le socle
PENTE_MM = 100.0          # à cette distance de sa place, il commence à monter la pente
ECART_SOCLE_MM = 130.0    # distance à garder autour du socle en chemin
DETOUR_MM = 250.0
DISTANCE_MAX_MM = 3000.0
VITESSE, VITESSE_LENTE, VITESSE_TOUR = 80.0, 40.0, 50.0
VITESSE_RECUL = 60.0
VITESSE_PENTE, PENTE_S = 70.0, 5.0
PENTE_MEMOIRE_S = 2.2     # étiquette non vue : ne pas rouler loin sans détecteur de vide
BRAS_BAS_MM, BRAS_LEVE_MM = 32.0, 50.0
TOLERANCE_DEG = 1.5
BLOCAGE_DEG = 14.0
ATTENTE_CONTACT_S = 5.0
VITESSE_POUSSEE = 150.0
POUSSEES_S = (2.5, 2.5, 2.5)
ATTENTE_POUSSEE_S = 1.5
SILENCE_MAX_S = 1.0
PAS_S = 0.04
ESSAIS = 3
ETIQUETTE_MM = 15.0       # de l'étiquette au centre de Cozmo sur le socle, mesuré au premier essai réel
CAMERA_MM = 5.0           # de ce centre à la caméra
PAS_RECHERCHE_DEG = 28.0
IMAGE_STABLE_S = 0.35     # laisser l'image se stabiliser après un mouvement
IMAGES_RECHERCHE, IMAGES_MESURE = 3, 7
CORRECTIONS = 4
EXPLORER_MM, EXPLORER_DEG = 500.0, (0, 120)
VERIFIER_MM, PISTES_MAX = 300.0, 4
RECULER_MM = 120.0
RECALE_MM, RECALE_DEG = 8.0, 3.0
MESURES_FAIBLES = 3
ENTRE_MESURES_S = 5.0

DOSSIER_IMAGES = Path(__file__).with_name("static") / "essais"


class Echec(Exception):
    """Le trajet s'arrête ; le texte dit pourquoi."""


def ecart_angle(degres):
    """Ramène un angle entre -180 et 180 : le tour le plus court."""
    return (degres + 180.0) % 360.0 - 180.0


def borne(valeur, bas, haut):
    return max(bas, min(haut, valeur))


def distance_segment(a, b, p=(0.0, 0.0)):
    dx, dy = b[0] - a[0], b[1] - a[1]
    longueur = dx * dx + dy * dy
    t = 0.0 if longueur == 0 else borne(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / longueur, 0, 1)
    return math.hypot(a[0] + t * dx - p[0], a[1] + t * dy - p[1])


def etapes(devant, cote):
    """Points de passage, vus du socle (devant, côté), sans jamais le percuter."""
    arrivee = (DEVANT_MM, 0.0)
    depart = (devant, cote)
    if distance_segment(depart, arrivee) >= ECART_SOCLE_MM:
        return [arrivee]
    lateral = math.copysign(DETOUR_MM, cote)
    coin = (DEVANT_MM, lateral)
    if distance_segment(depart, coin) >= ECART_SOCLE_MM:
        return [coin, arrivee]
    return [(devant, lateral), coin, arrivee]


class RetourSocle:
    def __init__(self, session):
        self.session = session
        self.auto = os.environ.get("COZMO_RETOUR_AUTO", "1") == "1"
        self.seuil = float(os.environ.get("COZMO_TENSION_RETOUR") or 3.6)
        self.etat = "socle inconnu"
        self._socle = None          # (x, y, angle, origine)
        self._client_socle = None
        self._annule = threading.Event()
        self._faibles = 0
        self._derniere_mesure = 0.0
        self._deja_tente = False
        self._en_cours = False
        self._origine = None
        self._ecartees = []
        self._derniere_image = None
        self._numero_image = 0

    # --- appelé à chaque message d'état du robot (environ 30 par seconde) ---

    def observer(self, cli):
        drapeaux = int(cli.robot_status or 0)
        if drapeaux & (SOULEVE | TOMBE):
            self.oublier("soulevé")
            self._faibles = 0
            return
        if self._socle and (cli is not self._client_socle or cli.pose.origin_id != self._socle[3]):
            self.oublier("repère perdu")
        if drapeaux & SUR_SOCLE:
            self._faibles, self._deja_tente = 0, False
            # Les contacts réagissent en retard : ne rien retenir en roulant.
            if not drapeaux & ROUES and not self._en_cours:
                p = cli.pose
                self._socle = (p.position.x, p.position.y, p.rotation.angle_z.degrees, p.origin_id)
                self._client_socle = cli
                self.etat = "sur le socle"
            return
        if self.etat == "sur le socle":
            self.etat = "socle mémorisé"
        self._surveiller_batterie(cli, drapeaux)

    def oublier(self, raison):
        if self._socle:
            log.info("Position du socle oubliée : %s", raison)
        self._socle = self._client_socle = None
        if not self._en_cours:
            self.etat = "socle inconnu"

    def _surveiller_batterie(self, cli, drapeaux):
        maintenant = time.monotonic()
        # Rouler fait chuter la tension : mesurer seulement à l'arrêt.
        if (not self.auto or self._deja_tente or self._en_cours or drapeaux & ROUES
                or maintenant - self._derniere_mesure < ENTRE_MESURES_S):
            return
        self._derniere_mesure = maintenant
        tension = float(cli.battery_voltage or 0.0)
        self._faibles = self._faibles + 1 if 0.5 < tension <= self.seuil else 0
        if self._faibles >= MESURES_FAIBLES:
            self._deja_tente = True
            self.session.submit("retour_socle", auto=True)

    # --- arrêt demandé : prioritaire sur le trajet en cours ---

    def annuler(self):
        self._annule.set()

    def fin_annulation(self):
        self._annule.clear()

    # --- commandes, exécutées dans le fil du robot ---

    def rentrer(self, auto=False):
        cli = self.session._require_cli()
        if cli is None:
            self.etat = "essai sans robot"
            return True
        if cli.robot_status & SUR_SOCLE:
            self.etat = "sur le socle"
            return True
        if auto:
            self._dire("Ma batterie est faible. Je rentre à la maison !")
        try:
            self._en_cours = True
            self.etat = "retour en cours"
            self._trajet(cli)
            self.etat = "sur le socle"
            log.info("Cozmo est sur son socle.")
            return True
        except Echec as raison:
            self.etat = f"retour raté : {raison}"
            log.warning("Retour au socle raté : %s", raison)
            if str(raison) not in ("arrêt demandé", "soulevé"):
                self._dire("Je n'arrive pas à rentrer. Tu peux me poser sur mon socle ?")
            return False
        finally:
            self._en_cours = False
            self._arret(cli)
            self._detecteur_vide(cli, True)

    def sortir(self):
        """Descend du socle tout droit. Le rebord du socle ressemble à un vide."""
        cli = self.session._require_cli()
        if cli is None or not cli.robot_status & SUR_SOCLE:
            return
        try:
            self._en_cours = True
            cap = cli.pose.rotation.angle_z.degrees
            self._origine = cli.pose.origin_id
            self._detecteur_vide(cli, False)
            self._rouler_droit(cli, DEVANT_MM / VITESSE_RECUL, VITESSE_RECUL, cap)
            self.etat = "socle mémorisé" if self._socle else "socle inconnu"
        except Echec as raison:
            self.etat = f"sortie ratée : {raison}"
            log.warning("Sortie du socle ratée : %s", raison)
        finally:
            self._en_cours = False
            self._arret(cli)
            self._detecteur_vide(cli, True)

    # --- trajet ---

    def _trajet(self, cli):
        try:
            cli.cancel_anim()
        except Exception:  # noqa: BLE001 - aucune animation en cours
            pass
        self._origine = cli.pose.origin_id
        self._ecartees = []
        self._detecteur_vide(cli, True)
        camera = self.session._camera_on
        if not camera:
            self.session._do_camera(True)
        try:
            self._trajet_camera(cli)
        finally:
            if not camera:
                self.session._do_camera(False)

    def _trajet_camera(self, cli):
        socle = self._socle[:3] if self._socle else None
        raison = "contacts non trouvés"
        recule = False
        for essai in range(1, ESSAIS + 1):
            self._detecteur_vide(cli, True)
            if socle:
                self._devant(cli, socle)
                self._tourner(cli, socle[2] + 180)
            vu = self._chercher(cli)
            if vu is None and socle and not recule:
                # Trop près ou mal éclairé : regarder une fois d'un peu plus loin.
                recule = True
                self._tourner(cli, socle[2])
                self._rouler_droit(cli, RECULER_MM / VITESSE, VITESSE, socle[2], vide=True)
                self._tourner(cli, socle[2] + 180)
                vu = self._chercher(cli)
            if vu:
                vu = self._ajuster(cli, vu)
                socle = vu or socle
            if vu:
                pass
            elif socle is None:
                socle = vu = self._ajuster(cli, self._explorer(cli))
                if socle is None:
                    raise Echec("étiquette du socle perdue de vue")
            else:
                log.info("Essai %d : étiquette non vue, position de mémoire", essai)
            cap = socle[2]
            self._tourner(cli, cap)

            self._detecteur_vide(cli, False)
            raison = self._monter(cli, socle, pousser=vu is not None)
            if raison is None:
                return
            log.info("Essai %d : %s", essai, raison)
            if vu:
                # Il est contre le socle ; ses roues ont patiné, donc sa position calculée a dérivé.
                socle = (cli.pose.position.x, cli.pose.position.y, cap)
            if essai < ESSAIS:
                self._rouler_droit(cli, DEVANT_MM / VITESSE_RECUL, VITESSE_RECUL, cap)
        raise Echec(raison)

    def _monter(self, cli, socle, pousser):
        """Recule sur le socle jusqu'aux contacts. Rend None si c'est réussi, sinon la raison."""
        cap = socle[2]
        depart = cli.pose_pitch.degrees
        # L'arrière monte, donc l'avant baisse : bras en bas, il frotterait par terre et bloquerait Cozmo.
        cli.set_lift_height(BRAS_LEVE_MM)
        time.sleep(0.5)

        def bilan(etape):
            log.info("%s : à %.0f mm de sa place, penché de %.0f degrés, de travers de %.0f degrés", etape,
                     self._reste(cli, socle), cli.pose_pitch.degrees - depart,
                     ecart_angle(cli.pose.rotation.angle_z.degrees - cap))

        approche = max(0.0, self._reste(cli, socle) - PENTE_MM) / VITESSE_RECUL
        if not self._rouler_droit(cli, approche, -VITESSE_RECUL, cap, jusqu_au_socle=True, axe=socle):
            self._arret(cli)
            bilan("Bloqué avant la pente")
            return "chenille coincée"
        droit = self._rouler_droit(cli, PENTE_S if pousser else PENTE_MEMOIRE_S, -VITESSE_PENTE, cap, jusqu_au_socle=True)
        self._arret(cli)
        bilan("Fin de la montée")
        if not droit:
            return "chenille coincée"
        if self._attendre_contact(cli, ATTENTE_POUSSEE_S):
            return None
        # Le détecteur de vide est coupé, donc il n'insiste que s'il vient de voir l'étiquette.
        poussees = POUSSEES_S if pousser else ()
        for i, elan in enumerate(poussees):
            if cli.robot_status & SUR_SOCLE:
                break
            log.info("Poussée %d vers le fond du socle", i + 1)
            if not self._rouler_droit(cli, elan, -VITESSE_POUSSEE, cap, jusqu_au_socle=True):
                self._arret(cli)
                return "chenille coincée"
            self._arret(cli)
            bilan("Après la poussée")
            # Les contacts ne sont parfois signalés qu'une fois les roues arrêtées.
            if self._attendre_contact(cli, ATTENTE_POUSSEE_S):
                return None
        self._arret(cli)
        return None if self._attendre_contact(cli, ATTENTE_CONTACT_S) else "contacts non trouvés"

    @staticmethod
    def _reste(cli, socle):
        """Distance à reculer, le long de l'axe du socle, jusqu'à sa place."""
        r = math.radians(socle[2])
        return (cli.pose.position.x - socle[0]) * math.cos(r) + (cli.pose.position.y - socle[1]) * math.sin(r)

    def _devant(self, cli, socle):
        """Va au point d'arrêt devant le socle, sans le percuter."""
        cx, cy, cap = socle
        c, s = math.cos(math.radians(cap)), math.sin(math.radians(cap))
        dx, dy = cli.pose.position.x - cx, cli.pose.position.y - cy
        if math.hypot(dx, dy) > DISTANCE_MAX_MM:
            raise Echec("socle trop loin")
        for devant, cote in etapes(dx * c + dy * s, -dx * s + dy * c):
            self._aller(cli, cx + devant * c - cote * s, cy + devant * s + cote * c)

    # --- caméra ---

    def _images(self, cli, nombre):
        """Images prises à l'arrêt, une fois le mouvement fini."""
        self._arret(cli)
        depuis = time.time() + IMAGE_STABLE_S
        fin = time.monotonic() + IMAGE_STABLE_S + 0.4 * nombre + 0.6
        images = []
        while len(images) < nombre and time.monotonic() < fin:
            self._controle(cli)
            with self.session._lock:
                image, instant = self.session._last_image, self.session._last_image_ts or 0.0
            if image is None or instant <= depuis:
                time.sleep(PAS_S)
                continue
            depuis = instant
            images.append(np.asarray(image.convert("L")))
        return images

    def _regarder(self, cli, nombre, moyenne=False):
        """Position (x, y, angle) du socle d'après la caméra, ou None."""
        images = self._images(cli, nombre)
        if moyenne and images:
            moyenne = np.mean(images, axis=0).astype(np.uint8)  # moins de grain, on voit plus loin
            if etiquette.reperer(moyenne, cli.head_angle.degrees):
                images = [moyenne]
        self._derniere_image = images[-1] if images else None
        self._garder(self._derniere_image, cli)
        vues = [v for v in (etiquette.reperer(i, cli.head_angle.degrees) for i in images) if v]
        if not vues or len(vues) * 2 < len(images):
            return None
        distance, cote, lacet = (statistics.median(getattr(v, n) for v in vues)
                                 for n in ("distance", "cote", "lacet"))
        log.info("Étiquette vue à %.0f mm, côté %.0f mm, angle %.0f degrés (%d images sur %d)",
                 distance, cote, lacet, len(vues), len(images))
        cap = cli.pose.rotation.angle_z.degrees
        c, s = math.cos(math.radians(cap)), math.sin(math.radians(cap))
        devant = distance + CAMERA_MM
        x = cli.pose.position.x + devant * c - cote * s
        y = cli.pose.position.y + devant * s + cote * c
        axe = ecart_angle(cap + 180 - lacet)
        r = math.radians(axe)
        return x + ETIQUETTE_MM * math.cos(r), y + ETIQUETTE_MM * math.sin(r), axe

    def _garder(self, image, cli):
        """Garde les 24 dernières images de la recherche, pour comprendre un essai raté.

        Elles restent dans l'application et disparaissent à sa mise à jour.
        """
        if image is None:
            return
        try:
            DOSSIER_IMAGES.mkdir(exist_ok=True)
            Image.fromarray(image).save(DOSSIER_IMAGES / f"{self._numero_image % 24:02d}.jpg", quality=90)
            log.info("Image %02d, tête à %.0f degrés", self._numero_image % 24, cli.head_angle.degrees)
            self._numero_image += 1
        except OSError:
            log.debug("image non gardée", exc_info=True)

    def _chercher(self, cli):
        """Regarde devant, puis fait un tour complet en s'arrêtant pour bien regarder."""
        self.etat = "cherche l'étiquette"
        cli.set_head_angle(0.0)
        cli.set_lift_height(BRAS_BAS_MM)
        time.sleep(0.6)
        depart = cli.pose.rotation.angle_z.degrees
        pas = math.ceil(360 / PAS_RECHERCHE_DEG)
        pistes = []
        for i in range(pas):
            if i:
                # Une fois à gauche, une fois à droite, de plus en plus loin.
                self._tourner(cli, depart + PAS_RECHERCHE_DEG * ((i + 1) // 2) * (1 if i % 2 else -1))
            vu = self._regarder(cli, IMAGES_RECHERCHE, moyenne=True)
            if vu:
                self.etat = "étiquette vue"
                return vu
            if self._derniere_image is not None:
                p, cap = cli.pose.position, cli.pose.rotation.angle_z.degrees
                for tourne, distance in etiquette.soupcons(self._derniere_image)[:2]:
                    r = math.radians(cap + tourne)
                    pistes.append((distance, p.x + distance * math.cos(r), p.y + distance * math.sin(r)))
        self._tourner(cli, depart)
        return self._verifier(cli, pistes)

    def _verifier(self, cli, pistes):
        """S'approche des taches qui pourraient être l'étiquette, les plus proches d'abord."""
        for _, x, y in sorted(pistes):
            if any(math.hypot(x - a, y - b) < 200 for a, b in self._ecartees):
                continue
            if len(self._ecartees) >= PISTES_MAX:
                break
            self._ecartees.append((x, y))
            log.info("Tache claire au loin, je vais voir de plus près")
            for _ in range(2):
                dx, dy = x - cli.pose.position.x, y - cli.pose.position.y
                reste, cap = math.hypot(dx, dy), math.atan2(dy, dx)
                avance = min(reste - VERIFIER_MM, 500.0)
                if avance > 20:
                    self._aller(cli, cli.pose.position.x + avance * math.cos(cap),
                                cli.pose.position.y + avance * math.sin(cap))
                self._tourner(cli, math.degrees(cap))
                vu = self._regarder(cli, IMAGES_RECHERCHE, moyenne=True)
                if vu:
                    self.etat = "étiquette vue"
                    return vu
        return None

    def _explorer(self, cli):
        """L'étiquette ne se reconnaît que d'assez près : chercher d'un peu plus loin."""
        depart = cli.pose.rotation.angle_z.degrees
        for tour in EXPLORER_DEG:
            r = math.radians(depart + tour)
            log.info("Étiquette non vue, je cherche un peu plus loin")
            self._aller(cli, cli.pose.position.x + EXPLORER_MM * math.cos(r),
                        cli.pose.position.y + EXPLORER_MM * math.sin(r))
            vu = self._chercher(cli)
            if vu:
                return vu
        raise Echec("étiquette du socle non trouvée")

    def _ajuster(self, cli, socle):
        """Se place devant le socle et mesure de nouveau, jusqu'à ce que la position ne change plus."""
        for _ in range(CORRECTIONS):
            self._devant(cli, socle)
            r = math.radians(socle[2])
            ex = socle[0] - ETIQUETTE_MM * math.cos(r) - cli.pose.position.x
            ey = socle[1] - ETIQUETTE_MM * math.sin(r) - cli.pose.position.y
            self._tourner(cli, math.degrees(math.atan2(ey, ex)))
            nouveau = None
            for tourne in (0, 14, -28):
                if tourne:
                    self._tourner(cli, cli.pose.rotation.angle_z.degrees + tourne)
                nouveau = self._regarder(cli, IMAGES_MESURE)
                if nouveau:
                    break
            if nouveau is None:
                log.info("Étiquette perdue de vue")
                return None  # une seule vue de loin ne suffit pas pour reculer
            bouge = math.hypot(nouveau[0] - socle[0], nouveau[1] - socle[1])
            tourne = abs(ecart_angle(nouveau[2] - socle[2]))
            socle = nouveau
            if bouge < RECALE_MM and tourne < RECALE_DEG:
                break
        return socle

    def _controle(self, cli, vide=True):
        """À chaque pas : tout ce qui doit arrêter le trajet."""
        if self._annule.is_set():
            raise Echec("arrêt demandé")
        if self.session._cli is not cli:
            raise Echec("connexion perdue")
        if time.time() - (self.session._last_state_ts or 0) > SILENCE_MAX_S:
            raise Echec("connexion perdue")
        drapeaux = int(cli.robot_status or 0)
        if drapeaux & (SOULEVE | TOMBE) or cli.pose.origin_id != self._origine:
            raise Echec("soulevé")
        if vide and drapeaux & VIDE:
            self._roues(cli, -VITESSE_LENTE, -VITESSE_LENTE)
            time.sleep(1.0)
            raise Echec("vide devant lui")
        return drapeaux

    def _aller(self, cli, x, y):
        dx, dy = x - cli.pose.position.x, y - cli.pose.position.y
        reste = math.hypot(dx, dy)
        if reste < 10:
            return
        cap = math.degrees(math.atan2(dy, dx))
        self._tourner(cli, cap)
        limite = time.monotonic() + reste / VITESSE_LENTE + 5
        while True:
            self._controle(cli)
            dx, dy = x - cli.pose.position.x, y - cli.pose.position.y
            r = math.radians(cap)
            avance = dx * math.cos(r) + dy * math.sin(r)
            if avance <= 5:
                break
            if time.monotonic() > limite:
                raise Echec("trajet trop long")
            if avance > 80:
                cap = math.degrees(math.atan2(dy, dx))
            self._rouler(cli, VITESSE if avance > 80 else VITESSE_LENTE, cap)
            time.sleep(PAS_S)
        self._arret(cli)
        time.sleep(0.2)

    def _tourner(self, cli, cap):
        limite = time.monotonic() + 15
        calme = 0
        while calme < 4:
            self._controle(cli)
            if time.monotonic() > limite:
                raise Echec("demi-tour bloqué")
            ecart = ecart_angle(cap - cli.pose.rotation.angle_z.degrees)
            if abs(ecart) <= TOLERANCE_DEG:
                self._arret(cli)
                calme += 1
            else:
                calme = 0
                v = math.copysign(borne(abs(ecart) * 1.2, 18, VITESSE_TOUR), ecart)
                self._roues(cli, -v, v)
            time.sleep(PAS_S)

    def _rouler_droit(self, cli, duree, vitesse, cap, jusqu_au_socle=False, axe=None, vide=False):
        """Faux si une chenille se coince (il pivote malgré la correction).

        Avec « axe », rejoint en reculant la ligne qui passe par le milieu du socle.
        """
        droit = cap
        fin = time.monotonic() + duree
        while time.monotonic() < fin:
            drapeaux = self._controle(cli, vide=vide)
            if jusqu_au_socle and drapeaux & SUR_SOCLE:
                break
            if axe:
                r = math.radians(droit)
                ecart = -(cli.pose.position.x - axe[0]) * math.sin(r) + (cli.pose.position.y - axe[1]) * math.cos(r)
                cap = droit + borne(ecart * 0.5, -8, 8)
            if abs(ecart_angle(cap - cli.pose.rotation.angle_z.degrees)) > BLOCAGE_DEG:
                return False
            self._rouler(cli, vitesse, cap)
            time.sleep(PAS_S)
        return True

    def _attendre_contact(self, cli, attente):
        fin = time.monotonic() + attente
        while time.monotonic() < fin:
            if self._controle(cli, vide=False) & SUR_SOCLE:
                return True
            time.sleep(PAS_S)
        return False

    # --- moteurs ---

    def _rouler(self, cli, vitesse, cap):
        maxi = abs(vitesse) * 0.4
        c = borne(ecart_angle(cap - cli.pose.rotation.angle_z.degrees) * 2, -maxi, maxi)
        self._roues(cli, vitesse - c, vitesse + c)

    @staticmethod
    def _roues(cli, gauche, droite):
        cli.drive_wheels(lwheel_speed=gauche, rwheel_speed=droite)

    @staticmethod
    def _arret(cli):
        try:
            cli.stop_all_motors()
        except Exception:  # noqa: BLE001 - connexion déjà coupée
            log.debug("arrêt non transmis", exc_info=True)

    @staticmethod
    def _detecteur_vide(cli, actif):
        import pycozmo

        try:
            cli.conn.send(pycozmo.protocol_encoder.EnableStopOnCliff(enable=actif))
        except Exception:  # noqa: BLE001 - connexion déjà coupée
            log.debug("détecteur de vide non réglé", exc_info=True)

    def _dire(self, texte):
        try:
            self.session._do_speak(text=texte)
        except Exception:  # noqa: BLE001 - la voix ne doit pas empêcher le retour
            log.warning("phrase non dite", exc_info=True)
