"""Ce que fait Cozmo dans une automatisation ou un script, étape par étape, en mots simples.

On lit la suite d'actions de Home Assistant sans la lancer. Une valeur peut dépendre d'un modèle :
on garde alors toutes les valeurs possibles, ou rien quand on ne sait pas les trouver.
"""
from __future__ import annotations

import ast
import json
import re

from .faces import FACE_NAMES
from .numeros import SPECTACLES
from .personality import ANIM_COMMANDS

TOUCHE = re.compile(r"\bha_cozmo\.|\b[a-z_]+\.cozmo(_|\b)")
GROUPES = {**{a.group: a.id for a in ANIM_COMMANDS if a.group}, **{g: i for i, g in SPECTACLES.items()}}
PROFONDEUR = 4
CHEMIN = re.compile(r"[a-zA-Z_]\w*(?:\.\w+|\[\s*[\w.'\"]+\s*\])*")
INCONNU = "…"


def liste(x) -> list:
    return [] if x is None else x if isinstance(x, list) else [x]


# --- Les modèles : toutes les valeurs possibles, ou None ---

def _filtres(expr) -> list:
    """Coupe sur les « | » qui ne sont pas dans un texte entre guillemets."""
    morceaux, garde, court = [], "", None
    for i, c in enumerate(expr):
        if court:
            court = None if c == court and expr[i - 1] != "\\" else court
        elif c in "'\"":
            court = c
        elif c == "|":
            morceaux.append(garde)
            garde = ""
            continue
        garde += c
    return [m.strip() for m in [*morceaux, garde]]


def _expression(expr, env):
    base, *filtres = _filtres(expr.strip())
    valeurs = None
    choix = re.fullmatch(r"('[^']*'|\"[^\"]*\")\s+if\s.+\selse\s+('[^']*'|\"[^\"]*\")", base, re.S)
    if choix:
        valeurs = [ast.literal_eval(c) for c in choix.groups()]
    elif re.fullmatch(CHEMIN, base):
        nom, *reste = re.findall(r"\w+|\[[^\]]*\]", base)
        valeurs = env.get(nom)
        for cle in reste:
            if valeurs is None:
                return None
            if cle.startswith("["):
                dedans = cle[1:-1].strip()
                cles = [dedans.strip("'\"")] if dedans[:1] in "'\"" else _expression(dedans, env)
            else:
                cles = [cle]
            if cles is None:
                return None
            valeurs = [v[c] for v in valeurs if isinstance(v, dict) for c in cles if c in v]
    else:
        try:
            valeurs = [ast.literal_eval(base)]
        except (ValueError, SyntaxError):
            return None
    for f in filtres:
        nom = re.match(r"\w*", f)[0]
        if nom in ("random", "first", "last") and valeurs is not None:
            valeurs = [x for v in valeurs for x in (v if isinstance(v, list) else [v])]
        elif nom not in ("trim", "default", "string", "int", "float", "round"):
            return None
    return valeurs


def valeurs(x, env):
    """Les valeurs possibles d'un champ. Dans un texte, ce qu'on ne sait pas devient « … »."""
    if not isinstance(x, str) or ("{{" not in x and "{%" not in x):
        return [x]
    seul = re.fullmatch(r"\s*\{\{((?:(?!\}\}).)*)\}\}\s*", x, re.S)
    if seul:
        return _expression(seul[1], env)
    if "{%" in x:
        # Un modèle à plusieurs cas : les mots écrits entre ses balises.
        ident = (env.get("trigger") or [{}])[0].get("id")
        tests, dits = " ".join(re.findall(r"\{%.*?%\}", x, re.S)), re.split(r"\{%.*?%\}", x, flags=re.S)
        mots = [d.strip() for d in dits if d.strip() and "{{" not in d]
        if ident and re.search(r"\{\{\s*trigger\.id\s*\}\}", x) and not re.search(rf"['\"]{re.escape(ident)}['\"]", tests):
            return [ident]
        return list(dict.fromkeys(mots)) or None
    textes = [x]
    for m in re.findall(r"\{\{.*?\}\}", x, re.S):
        possibles = _expression(m[2:-2], env)
        possibles = [INCONNU] if not possibles or len(possibles) > 6 else possibles
        textes = [t.replace(m, str(p), 1) for t in textes for p in possibles][:12]
    return textes


def _env(champs, env) -> dict:
    """Ajoute des variables, dans l'ordre où elles sont écrites."""
    env = dict(env)
    for nom, v in (champs or {}).items() if isinstance(champs, dict) else ():
        env[nom] = valeurs(v, env)
    return env


# --- Les étapes ---

def _couleur(v) -> str:
    try:
        return "#" + "".join(f"{max(0, min(255, int(c))):02x}" for c in v[:3])
    except (TypeError, ValueError):
        return ""


def _cibles(a) -> list:
    return [e for bloc in (a, a.get("target"), a.get("data")) if isinstance(bloc, dict) for e in liste(bloc.get("entity_id")) if isinstance(e, str)]


class Lecteur:
    def __init__(self, tout, briques) -> None:
        self.tout, self.briques = tout, briques  # briques(nom) : le contenu d'un numéro, ou None
        self.coupees = False  # lire aussi les actions coupées

    def etapes(self, suite, env=None) -> list:
        faites = []
        self._suivre(liste(suite), dict(env or {}), faites, 0)
        return faites

    def cas(self, suite, env) -> list:
        """[(nom, réglages)] quand une variable de l'automatisation fait plusieurs cas, sinon []."""
        for a in liste(suite):
            for nom, v in (a.get("variables") or {}).items() if isinstance(a, dict) and isinstance(a.get("variables"), dict) else ():
                if isinstance(v, str) and "{%" in v:
                    possibles = valeurs(v, env) or []
                    if len(possibles) > 1:
                        return [(p, {**env, "=" + nom: [p]}) for p in possibles]
        return []

    def _nom(self, entite) -> str:
        nom = self.tout["etats"].get(entite, {}).get("attributes", {}).get("friendly_name") or entite
        return re.sub(r"^cozmo\s*[–:-]\s*", "", nom, flags=re.I)

    @staticmethod
    def _ajouter(faites, sorte, possibles=None, **plus) -> None:
        if possibles is not None:
            possibles = [p for p in possibles if p not in ("", None, [])]
            if not possibles:
                return
            plus["valeurs"] = list(dict.fromkeys(map(str, possibles)))[:12]
        if sorte == "bouge":  # un seul geste pour la tête, le bras et les roues
            deja = next((f for f in faites if f["sorte"] == sorte), None)
            if deja:
                deja["valeurs"] += [v for v in plus["valeurs"] if v not in deja["valeurs"]]
                return
        etape = {"sorte": sorte, **plus}
        if etape not in faites:
            faites.append(etape)

    def _suivre(self, suite, env, faites, niveau) -> dict:
        for a in suite:
            if not isinstance(a, dict) or (a.get("enabled") is False and not self.coupees):
                continue
            if isinstance(a.get("variables"), dict):
                env = _env(a["variables"], env)
                env.update({n[1:]: v for n, v in env.items() if n.startswith("=")})  # le cas étudié
            service = a.get("action") or a.get("service")
            if isinstance(service, str):
                self._agir(service, a, env, faites, niveau)
            for cle in ("sequence", "then", "else", "parallel", "default"):
                env = self._suivre(liste(a.get(cle)), env, faites, niveau)
            for option in liste(a.get("choose")):
                self._suivre(liste(option.get("sequence")), env, faites, niveau)
            if isinstance(a.get("repeat"), dict):
                self._suivre(liste(a["repeat"].get("sequence")), env, faites, niveau)
        return env

    def _agir(self, service, a, env, faites, niveau) -> None:
        donnees = a.get("data") if isinstance(a.get("data"), dict) else {}
        lire = lambda cle: valeurs(donnees.get(cle), env)  # noqa: E731
        inconnu = [INCONNU]
        if service == "ha_cozmo.set_face":
            self._ajouter(faites, "visage", [v for v in lire("expression") or [] if v in FACE_NAMES] or (inconnu if lire("expression") is None else []))
        elif service == "ha_cozmo.speak":
            dits = lire("text")
            self._ajouter(faites, "dire", inconnu if dits is None else [d for t in dits for d in (valeurs(t, env) or inconnu)])
        elif service == "ha_cozmo.play":
            for nom in lire("name") or inconnu:
                self._jouer(str(nom), faites)
        elif service in ("ha_cozmo.set_head", "ha_cozmo.set_lift", "ha_cozmo.drive"):
            self._ajouter(faites, "bouge", ["roues" if service.endswith("drive") else "tête" if service.endswith("head") else "bras"])
        elif service == "select.select_option" and "select.cozmo_animation" in _cibles(a):
            self._ajouter(faites, "spectacle", [GROUPES.get(v, v) for v in lire("option") or inconnu])
        elif service == "light.turn_on" and TOUCHE.search(json.dumps(a)):
            self._ajouter(faites, "lumiere", [_couleur(c) for c in lire("rgb_color") or []])
        elif service.startswith("light.") and TOUCHE.search(json.dumps(a)):
            pass
        elif service in ("script.turn_on", "automation.trigger") or (service.startswith("script.") and service.count(".") == 1):
            noms = [service] if service.startswith("script.") and service != "script.turn_on" else [n for e in _cibles(a) for n in valeurs(e, env) or []]
            for nom in noms:
                c = self.tout["configs"].get(nom) or {}
                if niveau < PROFONDEUR and c:
                    champs = donnees.get("variables") if service == "script.turn_on" else donnees
                    dedans = _env(c.get("variables"), {**env, **_env(champs, env)})
                    avant = len(faites)
                    self._suivre(liste(c.get("sequence") or c.get("actions") or c.get("action")), dedans, faites, niveau + 1)
                    if len(faites) > avant:
                        continue
                self._ajouter(faites, "maison", [self._nom(nom)])
        else:
            cibles = [e for e in _cibles(a) if "{" not in e]
            self._ajouter(faites, "cozmo" if TOUCHE.search(json.dumps(a)) else "maison", [", ".join(map(self._nom, cibles)) or service])

    def _jouer(self, nom, faites) -> None:
        if nom.startswith("texte:"):
            self._ajouter(faites, "ecrire", [nom[6:]])
        elif nom.startswith("numero:"):
            self._ajouter(faites, "numero", [nom[7:]])
            for b in self.briques(nom[7:]) or []:
                sorte = b["sorte"]
                if sorte in ("visage", "animation"):
                    self._ajouter(faites, "spectacle" if sorte == "animation" else sorte, [b[sorte]])
                elif sorte in ("parler", "ecrire"):
                    self._ajouter(faites, "dire" if sorte == "parler" else sorte, [b["texte"]])
                elif sorte == "lumieres" and b.get("mode") != "eteint":
                    self._ajouter(faites, "lumiere", [b["couleur"]])
                elif sorte in ("tete", "bras", "roues"):
                    self._ajouter(faites, "bouge", ["tête" if sorte == "tete" else sorte])
                elif sorte.endswith("_socle"):
                    self._ajouter(faites, sorte)
        elif nom in ("retour_socle", "sortir_socle"):
            self._ajouter(faites, nom)
        else:
            self._ajouter(faites, "spectacle", [nom.removeprefix("spectacle:")])
