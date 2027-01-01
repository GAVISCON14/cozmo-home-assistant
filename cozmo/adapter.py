"""Adapte le compagnon de fclage au Pi : exécuté une fois, à la construction.

Chaque remplacement doit être trouvé exactement une fois, sinon la construction échoue.
"""
from pathlib import Path

RACINE = Path("/app/companion")

CHANGEMENTS = {
    # Le Wi-Fi de Cozmo ne doit jamais fournir de DNS à Home Assistant.
    "wifi.py": [(
        '        "ipv4.never-default",\n        "yes",\n        "ipv4.route-metric",',
        '        "ipv4.never-default",\n        "yes",\n        "ipv4.ignore-auto-dns",\n        "yes",\n        "ipv4.route-metric",',
    )],
    # Voix de secours en français.
    # Home Assistant appelle l'application depuis l'adresse du Pi : « local » accepte
    # donc toutes les adresses de cette machine, et pas seulement 127.0.0.1.
    "access.py": [(
        "        return _addr(ip).is_loopback\n    except ValueError:\n        return False\n",
        "        addr = _addr(ip)\n    except ValueError:\n        return False\n"
        "    if addr.is_loopback:\n        return True\n"
        "    if addr.is_unspecified or addr.is_multicast:\n        return False\n"
        "    import socket\n\n"
        "    famille = socket.AF_INET6 if addr.version == 6 else socket.AF_INET\n"
        "    try:\n        with socket.socket(famille, socket.SOCK_DGRAM) as essai:\n"
        "            essai.bind((str(addr), 0))  # refusé si l'adresse n'est pas à cette machine\n"
        "        return True\n    except OSError:\n        return False\n",
    )],
    # Vitesse réglable : monter la hauteur accélère la voix, donc Piper parle plus lentement avant.
    "tts.py": [
        ('        "-v",\n        "en",', '        "-v",\n        "fr",'),
        (
            "            voice.synthesize_wav(text, wf)\n",
            "            from piper import SynthesisConfig\n\n"
            '            vitesse = float(os.environ.get("COZMO_VITESSE_VOIX") or 0.9)\n'
            "            duree = (voice.config.length_scale or 1.0) * _pitch_factor() / vitesse\n"
            "            voice.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=duree))\n",
        ),
    ],
}

PHRASES = {
    '"Hello!", "Hello!")': '"Bonjour", "Bonjour !")',
    '"I\'m Cozmo", "Hi! I am Cozmo!")': '"Je suis Cozmo", "Salut ! Moi, c\'est Cozmo !")',
    '"Let\'s play", "Let\'s play!")': '"On joue", "On joue ?")',
    '"Whee!", "Wheee!")': '"Youhou", "Youhou !")',
    '"Yay!", "Yay!")': '"Ouais", "Ouais !")',
    '"Uh oh", "Uh oh!")': '"Oh oh", "Oh oh !")',
    '"Goodbye", "Goodbye!")': '"Au revoir", "Au revoir !")',
    '"Need charge", "I need a charge soon.")': '"Batterie faible", "J\'ai bientôt besoin de recharger.")',
}
CHANGEMENTS["personality.py"] = list(PHRASES.items())

# Retour au socle (retour_socle.py) : commandes, mémoire de la position et arrêt prioritaire.
CHANGEMENTS["robot.py"] = [
    (
        "        self._worker = threading.Thread(target=self._worker_loop,",
        "        from .ecran import Ecran\n        from .numeros import Numeros\n        from .phrases import Phrases\n        from .retour_socle import RetourSocle\n        from .sons import preparer\n        from .veille import Veille\n\n"
        "        self._ecran = Ecran()\n        self._numeros = Numeros(self)\n        self._phrases = Phrases(self)\n        self._retour = RetourSocle(self)\n        self._ecran.veille = Veille(self)\n        preparer()\n"
        "        self._worker = threading.Thread(target=self._worker_loop,",
    ),
    (
        "        self._cmd_q.put((cmd, kwargs))",
        '        if cmd == "stop":\n            self._retour.annuler()\n            self._numeros.annuler()\n        self._cmd_q.put((cmd, kwargs))',
    ),
    (
        "    def _do_stop(self) -> None:\n",
        "    def _do_stop(self) -> None:\n        self._retour.fin_annulation()\n        self._numeros.fin_annulation()\n",
    ),
    (
        '            "stop": self._do_stop,\n',
        '            "stop": self._do_stop,\n            "retour_socle": self._retour.rentrer,\n'
        '            "sortir_socle": self._retour.sortir,\n            "texte": self._ecran.ecrire,\n            "numero": self._numeros.jouer,\n            "ennui": self._ecran.veille.s_ennuyer,\n            "mouvement": self._ecran.veille.bouger,\n',
    ),
    (
        '        if name == "greet":\n',
        '        if name == "retour_socle":\n            self._retour.rentrer()\n            return\n'
        '        if name == "sortir_socle":\n            self._retour.sortir()\n            return\n'
        '        if name.startswith("texte:"):\n            self._ecran.ecrire(name[6:])\n            return\n'
        '        if name.startswith("numero:"):\n            self._numeros.jouer(name[7:])\n            return\n'
        '        if name.startswith("spectacle:"):\n            self._numeros.jouer(name[10:], [{"sorte": "animation", "animation": name[10:]}])\n            return\n'
        '        if name == "greet":\n',
    ),
    (
        "            self._on_charger = on_charger\n",
        "            self._on_charger = on_charger\n        self._retour.observer(cli)\n",
    ),
    (
        '                "charging": self._charging',
        '                "retour_socle": self._retour.etat,\n                "numero": self._numeros.en_cours,\n                "veille": self._ecran.veille.scene or self._ecran.veille.page,\n                "charging": self._charging',
    ),
    # Yeux vivants et texte (ecran.py), à la place des images fixes.
    (
        "        cli.enable_procedural_face(False)\n        interpolate_to(cli, key, previous)\n",
        "        self._ecran.visage(key)\n        self._ecran.brancher(cli)\n",
    ),
    (
        "            cli.enable_procedural_face(False)\n            cli.display_image(render_expression(expression))\n",
        "            self._ecran.visage(expression)\n            self._ecran.brancher(cli)\n",
    ),
    (
        '                log.info("powering off after the tired animation")\n',
        '                log.info("powering off after the tired animation")\n'
        "                cli.enable_procedural_face(False)\n",
    ),
]

# Atelier (numeros.py) : lire, enregistrer et supprimer les numéros.
CHANGEMENTS["server.py"] = [
    (
        '        elif target.suffix == ".css":\n',
        '        elif target.suffix == ".gif":\n            ctype = "image/gif"\n        elif target.suffix == ".css":\n',
    ),
    (
        '            if path == "/v1/catalog":\n',
        '            if path == "/v1/numeros":\n'
        '                self._send(*_json_bytes({"numeros": self.robot._numeros.liste(), "modeles": self.robot._numeros.modeles()}))\n                return\n'
        '            if path == "/v1/veille":\n'
        '                self._send(*_json_bytes(self.robot._ecran.veille.etat()))\n                return\n'
        '            if path == "/v1/phrases":\n'
        '                self._send(*_json_bytes(self.robot._phrases.etat()))\n                return\n'
        '            if path == "/v1/catalog":\n',
    ),
    (
        '            if path == "/v1/audio":\n',
        '            if path == "/v1/numeros":\n'
        '                nom = self.robot._numeros.enregistrer(self._read_json())\n'
        '                self._send(*_json_bytes({"ok": True, "nom": nom}))\n                return\n'
        '            if path == "/v1/numeros/supprimer":\n'
        '                self.robot._numeros.supprimer(self._read_json().get("nom"))\n'
        '                self._send(*_json_bytes({"ok": True}))\n                return\n'
        '            if path == "/v1/numeros/essayer":\n'
        '                from .numeros import verifier\n\n'
        '                essai = verifier(self._read_json())\n'
        '                self.robot.submit("numero", **essai)\n'
        '                self._send(*_json_bytes({"ok": True}))\n                return\n'
        '            if path == "/v1/phrases":\n'
        '                self._send(*_json_bytes({"ok": True, **self.robot._phrases.enregistrer(self._read_json())}))\n                return\n'
        '            if path == "/v1/reactions":\n'
        '                corps = self._read_json()\n'
        '                self.robot._phrases.couper(corps.get("id"), bool(corps.get("actif")), corps.get("evenement"))\n'
        '                self._send(*_json_bytes({"ok": True}))\n                return\n'
        '            if path == "/v1/veille":\n'
        '                self._send(*_json_bytes(self.robot._ecran.veille.regler(self._read_json())))\n                return\n'
        '            if path == "/v1/veille/essayer":\n'
        '                corps = self._read_json()\n'
        '                self.robot._ecran.veille.essayer(str(corps.get("humeur") or ""), str(corps.get("mouvement") or ""))\n'
        '                self._send(*_json_bytes({"ok": True}))\n                return\n'
        '            if path == "/v1/phrases/supprimer":\n'
        '                self.robot._phrases.supprimer(self._read_json().get("id"))\n'
        '                self._send(*_json_bytes({"ok": True}))\n                return\n'
        '            if path == "/v1/phrases/essayer":\n'
        '                self._send(*_json_bytes({"ok": True, "reponse": self.robot._phrases.essayer(self._read_json().get("phrase"))}))\n                return\n'
        '            if path == "/v1/audio":\n',
    ),
]

# Le Cozmo en version 2458 envoie l'angle du bras, en radians, à la place de sa hauteur.
import pycozmo  # noqa: E402

CHANGEMENTS[Path(pycozmo.__file__).with_name("client.py")] = [(
    "robot.LiftPosition(height=util.Distance(mm=pkt.lift_height_mm))",
    "robot.LiftPosition(angle=util.Angle(radians=pkt.lift_height_mm))",
), (
    # Les animations d'origine : rythme, écran et son (voir spectacles.py).
    "            self._ppclips[name] = anim.PreprocessedClip.from_anim_clip(clip)\n\n"
    "        ppclip = self._ppclips[name]\n        self.play_anim_ppclip(ppclip)\n",
    "\n        from companion.spectacles import jouer\n\n        jouer(self, clip)\n",
)]
# Une paupière creusée vers l'intérieur faisait échouer toute l'animation.
CHANGEMENTS[Path(pycozmo.__file__).with_name("procedural_face.py")] = [(
    "        draw.chord(((x3, y3), (x4, y4)), 0, 180, fill=1)\n",
    "        if y4 >= y3:\n            draw.chord(((x3, y3), (x4, y4)), 0, 180, fill=1)\n",
)]

# Envoi au rythme du robot, sinon son tampon déborde et coupe les phrases (voir cadence.py).
CHANGEMENTS[Path(pycozmo.__file__).with_name("anim_controller.py")] = [(
    "        timer = util.FPSTimer(robot.FRAME_RATE)\n",
    "        from companion.cadence import Cadence\n\n        timer = Cadence(self)\n",
), (
    "            audio_pkt, image_pkt, pkts = self.queue.get()\n",
    "            audio_pkt, image_pkt, pkts = self.queue.get()\n            self.trame_son = audio_pkt  # sa bouche suit le son (ecran.py)\n"
    "            if callable(image_pkt):\n                image_pkt = image_pkt()  # calculée au dernier moment (spectacles.py)\n"
    "            if self.animations_enabled:\n                timer.attendre(audio_pkt, image_pkt or self.last_image_pkt, pkts)\n",
)]

# Un paquet perdu en Wi-Fi n'était renvoyé que si Cozmo se taisait. Comme il parle sans arrêt, la file
# d'envoi se remplissait, plus rien ne partait, et Cozmo raccrochait. On renvoie dès qu'il n'accuse plus
# réception depuis ACK_TIMEOUT, même s'il parle encore.
CHANGEMENTS[Path(pycozmo.__file__).with_name("conn.py")] = [(
    "            self.window.acknowledge(seq)\n            self.last_ack = last_ack\n            self.last_ack_time = now\n",
    "            attendu = self.window.expected_seq\n"
    "            self.window.acknowledge(seq)\n            self.last_ack = last_ack\n"
    "            if (not self.last_ack_time or self.window.expected_seq != attendu\n"
    "                    or self.window.expected_seq == self.window.next_seq):\n"
    "                self.last_ack_time = now\n",
), (
    "                    seq = self.window.put(pkt)\n",
    "                    if self.last_ack_time and self.window.expected_seq == self.window.next_seq:\n"
    "                        self.last_ack_time = time.perf_counter()  # rien en attente : le délai part d'ici\n"
    "                    seq = self.window.put(pkt)\n",
), (
    # Une trame coupée en deux annonçait un paquet de trop.
    "                self._send_frame(to_frame, first_seq, seq, last_ack)\n                # Start new frame.\n",
    "                self._send_frame(to_frame, first_seq, (seq - 1) % MAX_SEQ, last_ack)\n                # Start new frame.\n",
)]

for nom, remplacements in CHANGEMENTS.items():
    fichier = RACINE / nom
    texte = fichier.read_text(encoding="utf-8")
    for avant, apres in remplacements:
        if texte.count(avant) != 1:
            raise SystemExit(f"{nom} : texte attendu introuvable ou en double : {avant!r}")
        texte = texte.replace(avant, apres)
    fichier.write_text(texte, encoding="utf-8")
# Les visages de l'Atelier : les mêmes que ceux du robot, en 128 x 64, un bit par point.
import base64  # noqa: E402
import json  # noqa: E402

VISAGES = {}
for expression in vars(pycozmo.expressions).values():
    if isinstance(expression, type) and issubclass(expression, pycozmo.procedural_face.ProceduralFace):
        VISAGES[expression.__name__.lower()] = base64.b64encode(expression().render().tobytes()).decode()
(RACINE / "static" / "visages.json").write_text(json.dumps(VISAGES), encoding="utf-8")
# Les humeurs du panneau : l'écran de Cozmo, filmé sans lui.
import subprocess  # noqa: E402
import sys  # noqa: E402

subprocess.run([sys.executable, "-c", "import pathlib; from companion.humeurs import apercus; apercus(pathlib.Path('companion/static/humeurs'))"],
               cwd=RACINE.parent, check=True)
print("Compagnon adapté.")
