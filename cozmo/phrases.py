"""Phrases dites à l'enceinte vocale, et automatisations qui font réagir Cozmo.

Tout reste dans Home Assistant : une phrase créée ici est une automatisation ordinaire, que l'on
retrouve et que l'on peut changer dans Home Assistant. L'application ne supprime que les siennes,
reconnaissables à leur identifiant. Dans les autres, elle coupe ou remet seulement ce que fait Cozmo,
avec le « enabled » de Home Assistant : le reste de l'automatisation continue. Après chaque changement, elle relance
Speech-to-Phrase, qui n'apprend les phrases qu'à son démarrage.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

from .details import TOUCHE, Lecteur
from .numeros import ANIMATIONS

log = logging.getLogger("ha_cozmo.phrases")

API = os.environ.get("COZMO_API_HA", "http://supervisor/core/api/")
WS = os.environ.get("COZMO_WS_HA", "ws://supervisor/core/websocket")
A_MOI = "cozmo_phrase_"
RECONNAISSANCE = "core_speech-to-phrase"
APPRENTISSAGE_S = 45.0   # mesuré sur un Raspberry Pi 5 : 34 s
REGROUPER_S = 3.0        # plusieurs changements de suite : un seul apprentissage
PHRASES_MAX = 60
COZMO = re.compile(r"\b(cosmo|cozmo)\b", re.I)
SORTES = ("numero", "spectacle", "dire", "automation", "script")
ACCENTS = {"poele": "poêle", "recuperateur": "récupérateur", "allume": "allumé", "fenetre": "fenêtre", "entree": "entrée",
           "a": "à", "arrivee": "arrivée", "depart": "départ", "reveil": "réveil", "lumiere": "lumière", "termine": "terminé"}


def liste(x) -> list:
    return [] if x is None else x if isinstance(x, list) else [x]


# --- les phrases ---

def lire_phrase(texte) -> str:
    """La phrase telle qu'on la dira : ni ponctuation, ni chiffres."""
    t = re.sub(r"[.,;:!?…«»\"]+", " ", str(texte or "").replace("’", "'"))
    t = re.sub(r"\s+", " ", t).strip(" -'")
    if not t:
        raise ValueError("écris la phrase à dire")
    if re.search(r"\d", t):
        raise ValueError("écris les nombres en lettres")
    if not re.fullmatch(r"[^\W_]+(?:[ '-]+[^\W_]+)*", t):
        raise ValueError("garde seulement des lettres dans la phrase")
    if len(t) > 80:
        raise ValueError("cette phrase est trop longue, 80 lettres au plus")
    if len(t.split()) < 2:
        raise ValueError("mets au moins deux mots, pour que l'enceinte ne se trompe pas")
    return COZMO.sub("Cozmo", t)


def modele(phrase) -> str:
    """« Cozmo » est un nom rare : « robot » marche aussi."""
    return COZMO.sub("(Cozmo|robot)", phrase)


def variantes(motif, maximum=64) -> list:
    """Les phrases d'un motif de Home Assistant : (a|b), [facultatif]. Les autres écritures restent telles quelles."""
    faites, reste = [], [str(motif)]
    while reste and len(faites) < maximum:
        t = reste.pop(0)
        m = re.search(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]", t)
        if not m:
            faites.append(re.sub(r"\s+", " ", t).strip())
            continue
        choix = (m[1] if m[1] is not None else m[2]).split("|") + ([""] if m[2] is not None else [])
        reste = [t[:m.start()] + c + t[m.end():] for c in choix] + reste
    return faites


def _cle(phrase) -> str:
    return re.sub(r"[^\w]+", " ", phrase.lower()).strip()


# --- ce que fait une automatisation, en mots simples ---

def _parcourir(x):
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from _parcourir(v)
    elif isinstance(x, list):
        for v in x:
            yield from _parcourir(v)


def gestes(sequence, scripts) -> tuple:
    """(actions de Cozmo, les autres) : seules les actions qui appellent un service comptent."""
    siens, autres = [], []
    for a in _parcourir(sequence):
        service = a.get("action") or a.get("service")
        if isinstance(service, str):
            texte = json.dumps(a, ensure_ascii=False)
            (siens if TOUCHE.search(texte) or any(x in texte for x in scripts) else autres).append(a)
        elif "event" in a or "scene" in a or ("device_id" in a and "type" in a and "domain" in a):
            autres.append(a)
    return siens, autres


def _coupe(x) -> bool:
    return x.get("enabled") is False


def _cibles(action) -> list:
    return [e for bloc in (action, action.get("target"), action.get("data")) if isinstance(bloc, dict)
            for e in liste(bloc.get("entity_id")) if isinstance(e, str)]


def _joli(nom) -> str:
    mots = [ACCENTS.get(m, m) for m in str(nom).replace("-", "_").split("_") if m]
    nom = re.sub(r"\blave (linge|vaisselle)", r"lave-\1", " ".join(mots))
    return nom[:1].upper() + nom[1:]


def _titre(nom) -> str:
    return re.sub(r"^cozmo\s*[–:-]\s*", "", str(nom or ""), flags=re.I)


def resumer(sequence) -> str:
    """« Il change de visage, parle et joue un spectacle »"""
    faits = []
    for a in _parcourir(sequence):
        service = str(a.get("action") or a.get("service") or "")
        nom = str((a.get("data") or {}).get("name", "")) if isinstance(a.get("data"), dict) else ""
        fait = {"ha_cozmo.set_face": "change de visage", "ha_cozmo.speak": "parle"}.get(service)
        if service == "ha_cozmo.play":
            fait = next((f for debut, f in (("texte:", "écrit sur son écran"), ("numero:", "joue un numéro"), ("retour_socle", "rentre sur son socle"),
                                            ("sortir_socle", "sort de son socle")) if nom.startswith(debut)), "joue une animation")
        elif service.startswith("weather.") or "weather." in str(a.get("value_template", "")):
            fait = "regarde la météo"
        if fait and fait not in faits:
            faits.append(fait)
    if not faits:
        return ""
    return "Il " + (faits[0] if len(faits) == 1 else ", ".join(faits[:-1]) + " et " + faits[-1])


def lire_action(sequence, declencheur="") -> dict:
    """La première action reconnue : {sorte, valeur}."""
    for a in _parcourir(sequence):
        service = str(a.get("action") or a.get("service") or "")
        donnees = a.get("data") if isinstance(a.get("data"), dict) else {}
        nom = str(donnees.get("name", ""))
        if service == "ha_cozmo.play" and nom.startswith("numero:"):
            return {"sorte": "numero", "valeur": nom[7:]}
        if service == "ha_cozmo.play" and nom:
            return {"sorte": "spectacle", "valeur": nom.removeprefix("spectacle:")}
        if service == "ha_cozmo.speak":
            return {"sorte": "dire", "valeur": str(donnees.get("text", ""))}
        if service in ("automation.trigger", "script.turn_on"):
            for e in _cibles(a):
                e = declencheur if "trigger.id" in e else e
                if e.startswith(("automation.", "script.")):
                    return {"sorte": e.split(".")[0], "valeur": e}
        elif service.startswith("script.") and service.count(".") == 1 and service not in ("script.reload", "script.toggle", "script.turn_off"):
            return {"sorte": "script", "valeur": service}
    return {"sorte": "autre", "valeur": ""}


def ecrire_action(sorte, valeur) -> dict:
    if sorte == "numero":
        return {"action": "ha_cozmo.play", "data": {"name": f"numero:{valeur}"}}
    if sorte == "spectacle":
        return {"action": "ha_cozmo.play", "data": {"name": f"spectacle:{valeur}"}}
    if sorte == "dire":
        return {"action": "ha_cozmo.speak", "data": {"text": valeur}}
    if sorte == "automation":
        return {"action": "automation.trigger", "target": {"entity_id": valeur}, "data": {"skip_condition": True}}
    return {"action": "script.turn_on", "target": {"entity_id": valeur}}


# --- Home Assistant ---

class HomeAssistant:
    """Lecture d'un seul coup par la liaison WebSocket, écriture par l'API."""

    def __init__(self) -> None:
        self.jeton = os.environ.get("SUPERVISOR_TOKEN", "")

    def lire(self) -> dict:
        import websocket

        if not self.jeton:
            raise ValueError("l'application n'a pas accès à Home Assistant")
        ws = websocket.create_connection(WS, timeout=15)
        try:
            numero = 0

            def demander(sorte, **champs):
                nonlocal numero
                numero += 1
                ws.send(json.dumps({"id": numero, "type": sorte, **champs}))
                return numero

            json.loads(ws.recv())
            ws.send(json.dumps({"type": "auth", "access_token": self.jeton}))
            if json.loads(ws.recv()).get("type") != "auth_ok":
                raise ValueError("Home Assistant refuse l'accès à l'application")

            def reponses(attendues):
                faites = {}
                while len(faites) < len(attendues):
                    r = json.loads(ws.recv())
                    if r.get("type") == "result" and r["id"] in attendues:
                        faites[r["id"]] = r.get("result") if r.get("success") else None
                return faites

            n = demander("get_states")
            etats = {e["entity_id"]: e for e in reponses({n})[n] or []}
            demandes = {demander(f"{e.split('.')[0]}/config", entity_id=e): e for e in etats if e.startswith(("automation.", "script."))}
            configs = {demandes[i]: (r or {}).get("config") or {} for i, r in reponses(set(demandes)).items()} if demandes else {}
            return {"etats": etats, "configs": configs}
        finally:
            ws.close()

    def appeler(self, chemin, corps=None, methode="POST", delai=20):
        demande = urllib.request.Request(API + chemin, None if corps is None else json.dumps(corps).encode(), method=methode,
                                         headers={"Authorization": "Bearer " + self.jeton, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(demande, timeout=delai) as r:
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            try:
                raison = json.loads(e.read()).get("message") or e.reason
            except (ValueError, AttributeError):
                raison = e.reason
            raise ValueError(f"Home Assistant refuse : {raison}") from e
        except OSError as e:
            raise ValueError("Home Assistant ne répond pas") from e


class Phrases:
    def __init__(self, session, ha=None) -> None:
        self.session, self.ha = session, ha or HomeAssistant()
        self._verrou, self._minuterie = threading.Lock(), None
        self._prete_a = 0.0
        self.apprentissage = "pret"      # pret, en_cours ou manuel

    def _automatisations(self, tout) -> list:
        return [(e, c, tout["etats"][e]) for e, c in tout["configs"].items() if e.startswith("automation.") and c]

    @staticmethod
    def _nom(tout, entite) -> str:
        return tout["etats"].get(entite, {}).get("attributes", {}).get("friendly_name") or entite

    def _dire_action(self, tout, action, sequence) -> dict:
        sorte, valeur = action["sorte"], action["valeur"]
        detail, manque = "", False
        if sorte == "numero":
            titre, manque = valeur, not self._numero_existe(valeur)
        elif sorte in ("automation", "script"):
            config, manque = tout["configs"].get(valeur) or {}, valeur not in tout["etats"]
            titre = _titre(self._nom(tout, valeur))
            detail = config.get("description") or resumer(config.get("sequence") or config.get("actions") or config.get("action") or [])
        elif sorte == "autre":
            titre, detail = "", resumer(sequence)
        else:
            titre = valeur
        return {**action, "titre": titre, "detail": detail, "manque": manque}

    def _numero_existe(self, nom) -> bool:
        n = self.session._numeros
        return any(x["nom"].casefold() == nom.casefold() for x in [*n.liste(), *n.modeles()])

    def etat(self) -> dict:
        """Tout ce que montre l'onglet Phrases."""
        tout = self.ha.lire()
        scripts = {e for e, c in tout["configs"].items() if e.startswith("script.") and TOUCHE.search(json.dumps(c))}
        lecteur = Lecteur(tout, self._briques)
        phrases, reactions, possibles = [], [], {"automation": [], "script": []}
        for entite, c, etat in self._automatisations(tout):
            ident, texte = str(c.get("id") or ""), json.dumps(c, ensure_ascii=False)
            declencheurs = [t for t in liste(c.get("triggers") or c.get("trigger")) if isinstance(t, dict)]
            suite = c.get("actions") or c.get("action") or []
            mienne = ident.startswith(A_MOI)
            if not mienne:
                possibles["automation"].append({"id": entite, "nom": self._nom(tout, entite)})
            if not mienne and not TOUCHE.search(texte) and not any(s in texte for s in scripts):
                continue
            nom, active = _titre(self._nom(tout, entite)), etat.get("state") == "on"
            autres, phrases_ici = [], []
            for t in declencheurs:
                if (t.get("trigger") or t.get("platform")) != "conversation":
                    autres.append(t)
                    continue
                dites = list(dict.fromkeys(variantes(m)[0] for m in liste(t.get("command"))))
                action = lire_action(suite, str(t.get("id") or ""))
                phrases_ici.append(dites)
                phrases.append({"id": ident if mienne else "", "phrases": dites, "active": active, "source": nom,
                                "action": self._dire_action(tout, action, suite),
                                "fait": lecteur.etapes(suite, {"trigger": [{"id": str(t.get("id") or "")}]})})
            siens, reste = gestes(suite, scripts)
            lecteur.coupees = bool(siens) and all(map(_coupe, siens))  # Cozmo est coupé : dire quand même ce qu'il ferait
            if autres and siens:
                # Un événement ne se coupe seul que si l'automatisation ne sert qu'à Cozmo.
                reactions.append({"id": ident, "nom": nom, "active": active, "description": c.get("description") or "",
                                  "cozmo": not all(map(_coupe, siens)), "seul": not reste and len(phrases_ici) == 0,
                                  "quand": self._quand(tout, autres, suite, lecteur)})
            lecteur.coupees = False
        for entite, c in tout["configs"].items():
            if entite.startswith("script.") and not any(isinstance(f, dict) and f.get("required") for f in (c.get("fields") or {}).values()):
                possibles["script"].append({"id": entite, "nom": self._nom(tout, entite)})
        for p in possibles.values():
            p.sort(key=lambda x: x["nom"].casefold())
        phrases.sort(key=lambda p: (not p["id"], p["phrases"][0].casefold() if p["phrases"] else ""))
        return {"phrases": phrases, "reactions": reactions, "possibles": possibles, "apprentissage": self._apprentissage()}

    def _briques(self, nom):
        n = self.session._numeros
        return next((x["briques"] for x in [*n.liste(), *n.modeles()] if x["nom"].casefold() == nom.casefold()), None)

    def _quand(self, tout, declencheurs, suite, lecteur) -> list:
        """Une ligne par événement, avec le détail de ce que fait Cozmo, et de chaque cas s'il y en a."""
        lignes = {}
        for t in declencheurs:
            nom, env = self._evenement(tout, t), {"trigger": [{"id": str(t.get("id") or "")}]}
            ligne = lignes.setdefault(nom, {"nom": nom, "actif": False, "cas": []})
            ligne["actif"] = ligne["actif"] or not _coupe(t)
            for titre, reglages in lecteur.cas(suite, env) or [("", env)]:
                cas = {"nom": _joli(titre) if titre else "", "fait": lecteur.etapes(suite, reglages)}
                if cas not in ligne["cas"]:
                    ligne["cas"].append(cas)
        return list(lignes.values())

    def _evenement(self, tout, t) -> str:
        """Le nom d'un déclencheur ; ceux du même nom ne font qu'un événement."""
        ident = str(t.get("id") or "")
        if t.get("alias"):
            return str(t["alias"])
        if ident and not ident.isdigit() and "." not in ident:
            return _joli(ident)
        entites = _cibles(t)
        nom = ", ".join(self._nom(tout, e) for e in entites[:2]) or {"time": f"À {t.get('at')}", "sun": "Lever ou coucher du soleil"}.get(
            str(t.get("trigger") or t.get("platform")), "Un événement de la maison")
        if entites and isinstance(t.get("to"), str):
            nom += " : " + {"on": "activé", "off": "arrêté"}.get(t["to"], t["to"])
        return nom

    def couper(self, ident, actif, evenement=None) -> None:
        """Coupe ou remet ce que fait Cozmo, pour toute l'automatisation ou pour un seul événement."""
        ident = str(ident or "")
        if not re.fullmatch(r"[\w-]+", ident):
            raise ValueError("cette automatisation se change dans Home Assistant")
        with self._verrou:
            tout = self.ha.lire()
            scripts = {e for e, c in tout["configs"].items() if e.startswith("script.") and TOUCHE.search(json.dumps(c))}
            # La version enregistrée, et non celle en mémoire : c'est elle que l'on réécrit.
            c = self.ha.appeler(f"config/automation/config/{ident}", methode="GET")
            if not isinstance(c, dict):
                raise ValueError("cette automatisation n'existe plus")
            declencheurs = [t for t in liste(c.get("triggers") or c.get("trigger")) if isinstance(t, dict)]
            siens, reste = gestes(c.get("actions") or c.get("action") or [], scripts)
            if evenement is None:
                cibles = siens
            elif reste or any((t.get("trigger") or t.get("platform")) == "conversation" for t in declencheurs):
                raise ValueError("cette automatisation ne sert pas qu'à Cozmo")
            else:
                cibles = [t for t in declencheurs if self._evenement(tout, t) == evenement]
            if not cibles:
                raise ValueError("cette automatisation a changé, rouvre la page")
            for x in cibles:
                if actif:
                    x.pop("enabled", None)
                else:
                    x["enabled"] = False
            self.ha.appeler(f"config/automation/config/{ident}", {k: v for k, v in c.items() if k != "id"})
        log.info("Réactions « %s », %s : Cozmo %s", c.get("alias"), evenement or "tout", "réagit" if actif else "ne réagit plus")

    # --- créer, changer, supprimer ---

    def enregistrer(self, corps) -> dict:
        dites = [lire_phrase(p) for p in liste(corps.get("phrases")) if str(p or "").strip()][:3]
        dites = list({_cle(p): p for p in dites}.values())
        if not dites:
            raise ValueError("écris la phrase à dire")
        sorte, valeur = corps.get("sorte"), str(corps.get("valeur") or "").strip()
        if sorte not in SORTES:
            raise ValueError("choisis ce que Cozmo doit faire")
        if not valeur:
            raise ValueError("écris ce que Cozmo doit dire" if sorte == "dire" else "choisis ce que Cozmo doit faire")
        if sorte == "dire" and (len(valeur) > 400 or "{{" in valeur or "{%" in valeur):
            raise ValueError("ce texte est trop long ou contient des accolades")
        if sorte == "numero" and not self._numero_existe(valeur):
            raise ValueError("ce numéro n'existe plus")
        if sorte == "spectacle" and valeur not in ANIMATIONS:
            raise ValueError("ce spectacle n'existe pas")
        with self._verrou:
            tout = self.ha.lire()
            if sorte in ("automation", "script") and (not valeur.startswith(sorte + ".") or valeur not in tout["etats"]):
                raise ValueError("cette automatisation n'existe plus")
            autos = self._automatisations(tout)
            siennes = {str(c.get("id")) for _, c, _ in autos if str(c.get("id") or "").startswith(A_MOI)}
            ident = str(corps.get("id") or "")
            if ident and ident not in siennes:
                raise ValueError("cette phrase n'existe plus")
            if not ident and len(siennes) >= PHRASES_MAX:
                raise ValueError(f"{PHRASES_MAX} phrases au plus")
            voulues = {_cle(v) for p in dites for v in variantes(modele(p))}
            for entite, c, _ in autos:
                if ident and c.get("id") == ident:
                    continue
                for t in liste(c.get("triggers") or c.get("trigger")):
                    if isinstance(t, dict) and (t.get("trigger") or t.get("platform")) == "conversation":
                        for v in (v for m in liste(t.get("command")) for v in variantes(m)):
                            if _cle(v) in voulues:
                                raise ValueError(f"« {v} » sert déjà à « {_titre(self._nom(tout, entite))} »")
            ident = ident or f"{A_MOI}{int(time.time() * 1000)}"
            self.ha.appeler(f"config/automation/config/{ident}", {
                "alias": f"Cozmo – Phrase : {dites[0]}",
                "description": "Créée dans l'application Cozmo, onglet Phrases.",
                "triggers": [{"trigger": "conversation", "command": [modele(p) for p in dites]}],
                "conditions": [],
                "actions": [{"set_conversation_response": "D'accord"}, ecrire_action(sorte, valeur)],
                "mode": "queued",
            })
        log.info("Phrase « %s » : %s %s", dites[0], sorte, valeur)
        self._apprendre()
        return {"id": ident, "phrases": dites}

    def supprimer(self, ident) -> None:
        if not re.fullmatch(A_MOI + r"\d+", str(ident or "")):
            raise ValueError("cette phrase se change dans Home Assistant")
        with self._verrou:
            self.ha.appeler(f"config/automation/config/{ident}", methode="DELETE")
        self._apprendre()

    def essayer(self, phrase) -> str:
        """Comme si on l'avait dite, sans l'enceinte."""
        r = self.ha.appeler("conversation/process", {"text": str(phrase or ""), "language": "fr"}, delai=30)
        reponse = (r or {}).get("response") or {}
        dit = reponse.get("speech", {}).get("plain", {}).get("speech", "")
        if reponse.get("response_type") == "error":
            raise ValueError(dit or "Home Assistant ne connaît pas encore cette phrase")
        return dit

    # --- apprentissage de l'enceinte ---

    def _apprentissage(self) -> str:
        if self.apprentissage == "en_cours" and time.monotonic() >= self._prete_a:
            self.apprentissage = "pret"
        return self.apprentissage

    def _apprendre(self) -> None:
        self.apprentissage, self._prete_a = "en_cours", time.monotonic() + REGROUPER_S + APPRENTISSAGE_S
        if self._minuterie:
            self._minuterie.cancel()
        self._minuterie = threading.Timer(REGROUPER_S, self._relancer)
        self._minuterie.daemon = True
        self._minuterie.start()

    def _relancer(self) -> None:
        for service, cle in (("app_restart", "app"), ("addon_restart", "addon")):  # l'ancien nom sert avant Home Assistant 2026.2
            try:
                self.ha.appeler(f"services/hassio/{service}", {cle: RECONNAISSANCE}, delai=60)
                self._prete_a = time.monotonic() + APPRENTISSAGE_S
                log.info("Speech-to-Phrase relancé : il apprend les phrases")
                return
            except ValueError as e:
                raison = e
        self.apprentissage = "manuel"
        log.warning("Speech-to-Phrase non relancé : %s", raison)
