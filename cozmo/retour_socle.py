"""Retour de Cozmo à son socle, à partir de la position calculée par le robot.

Cozmo ne sait pas reconnaître son socle avec PyCozmo. Il retient donc sa position
tant qu'il est posé dessus, revient devant, puis recule jusqu'aux contacts.
La position est oubliée s'il est soulevé ou si la connexion est coupée.

Méthode et mesures reprises du projet SmartCozmo (Apache-2.0) :
https://github.com/sun4git/SmartCozmo/blob/main/docs/return-to-charger.md
"""
import logging
import math
import os
import threading
import time

log = logging.getLogger("retour_socle")

SOULEVE, TOMBE, SUR_SOCLE, VIDE, ROUES = 0x8, 0x20, 0x1000, 0x4000, 0x8000

DEVANT_MM = 150.0         # point d'arrêt devant le socle
MARGE_RECUL_MM = 50.0     # recul en plus, pour monter sur les contacts
ECART_SOCLE_MM = 130.0    # distance à garder autour du socle en chemin
DETOUR_MM = 250.0
DISTANCE_MAX_MM = 3000.0
VITESSE, VITESSE_LENTE, VITESSE_TOUR = 80.0, 40.0, 50.0
VITESSE_RECUL = 60.0
TOLERANCE_DEG = 1.5
BLOCAGE_DEG = 10.0
ATTENTE_CONTACT_S = 10.0
SILENCE_MAX_S = 1.0
PAS_S = 0.04
ESSAIS = 2
MESURES_FAIBLES = 3
ENTRE_MESURES_S = 5.0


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
        socle = self._socle
        if socle is None:
            raise Echec("socle inconnu")
        try:
            cli.cancel_anim()
        except Exception:  # noqa: BLE001 - aucune animation en cours
            pass
        raison = "contacts non trouvés"
        for essai in range(1, ESSAIS + 1):
            self._detecteur_vide(cli, True)
            cx, cy, cap, _ = socle
            c, s = math.cos(math.radians(cap)), math.sin(math.radians(cap))
            dx, dy = cli.pose.position.x - cx, cli.pose.position.y - cy
            if math.hypot(dx, dy) > DISTANCE_MAX_MM:
                raise Echec("socle trop loin")
            for devant, cote in etapes(dx * c + dy * s, -dx * s + dy * c):
                self._aller(cli, cx + devant * c - cote * s, cy + devant * s + cote * c)
            self._tourner(cli, cap)

            self._detecteur_vide(cli, False)
            duree = (DEVANT_MM + MARGE_RECUL_MM) / VITESSE_RECUL
            droit = self._rouler_droit(cli, duree, -VITESSE_RECUL, cap, jusqu_au_socle=True)
            self._arret(cli)
            if droit and self._attendre_contact(cli):
                return
            raison = "contacts non trouvés" if droit else "chenille coincée"
            log.info("Essai %d : %s", essai, raison)
            if essai < ESSAIS:
                self._rouler_droit(cli, DEVANT_MM / VITESSE_RECUL, VITESSE_RECUL, cap)
        raise Echec(raison)

    def _controle(self, cli, vide=True):
        """À chaque pas : tout ce qui doit arrêter le trajet."""
        if self._annule.is_set():
            raise Echec("arrêt demandé")
        if self.session._cli is not cli:
            raise Echec("connexion perdue")
        if time.time() - (self.session._last_state_ts or 0) > SILENCE_MAX_S:
            raise Echec("connexion perdue")
        drapeaux = int(cli.robot_status or 0)
        if drapeaux & (SOULEVE | TOMBE) or self._socle is None:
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

    def _rouler_droit(self, cli, duree, vitesse, cap, jusqu_au_socle=False):
        """Faux si une chenille se coince (il pivote malgré la correction)."""
        fin = time.monotonic() + duree
        while time.monotonic() < fin:
            drapeaux = self._controle(cli, vide=False)
            if jusqu_au_socle and drapeaux & SUR_SOCLE:
                break
            if abs(ecart_angle(cap - cli.pose.rotation.angle_z.degrees)) > BLOCAGE_DEG:
                return False
            self._rouler(cli, vitesse, cap)
            time.sleep(PAS_S)
        return True

    def _attendre_contact(self, cli):
        fin = time.monotonic() + ATTENTE_CONTACT_S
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
