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
    "tts.py": [('        "-v",\n        "en",', '        "-v",\n        "fr",')],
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

for nom, remplacements in CHANGEMENTS.items():
    fichier = RACINE / nom
    texte = fichier.read_text(encoding="utf-8")
    for avant, apres in remplacements:
        if texte.count(avant) != 1:
            raise SystemExit(f"{nom} : texte attendu introuvable ou en double : {avant!r}")
        texte = texte.replace(avant, apres)
    fichier.write_text(texte, encoding="utf-8")
print("Compagnon adapté.")
