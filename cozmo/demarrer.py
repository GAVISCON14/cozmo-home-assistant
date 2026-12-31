"""Lit les réglages de Home Assistant, prépare les données, puis lance le compagnon."""
import json
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

DONNEES = Path("/data")
ARCHIVE = (
    "https://media.githubusercontent.com/media/cristobalraya/cozmo-archive/"
    "master/applications/com.anki.cozmo_3.4.0-1204_plus_OBB.zip"
)


def dire(texte: str) -> None:
    print(f"[cozmo] {texte}", flush=True)


def installer_animations(base: Path) -> None:
    """Télécharge une seule fois les animations d'origine de Cozmo."""
    import pycozmo

    cible = Path(pycozmo.util.get_cozmo_asset_dir())
    temoin = base / "animations_ok"
    if temoin.exists():
        return
    travail = base / "telechargement"
    shutil.rmtree(travail, ignore_errors=True)
    travail.mkdir(parents=True)
    dire("Premier démarrage : téléchargement des animations, plusieurs minutes.")
    paquet = travail / "obb.zip"
    with urllib.request.urlopen(ARCHIVE, timeout=60) as source, open(paquet, "wb") as f:
        shutil.copyfileobj(source, f, 1024 * 256)
    interne = "Android/obb/com.anki.cozmo/main.1204.com.anki.cozmo.obb"
    with zipfile.ZipFile(paquet) as z:
        z.extract(interne, travail)
    cible.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(travail / interne) as z:
        z.extractall(cible.parent)
    son = cible / "cozmo_resources" / "sound"
    if (son / "AudioAssets.zip").exists():
        with zipfile.ZipFile(son / "AudioAssets.zip") as z:
            z.extractall(son)
    shutil.rmtree(travail)
    temoin.touch()
    dire("Animations installées.")


def main() -> None:
    options = json.loads((DONNEES / "options.json").read_text(encoding="utf-8"))
    essai = bool(options.get("essai_sans_robot"))
    ssid = (options.get("ssid") or "").strip()
    if not essai and (ssid in ("", "Cozmo_") or not options.get("mot_de_passe")):
        dire("Il manque le nom ou le mot de passe du Wi-Fi de Cozmo dans la configuration.")
        sys.exit(1)

    base = DONNEES / "cozmo"
    os.environ.update(
        {
            "PYCOZMO_DIR": str(base / "pycozmo"),
            "COZMO_PIPER_DIR": str(base / "voix"),
            "COZMO_PIPER_VOICE": options.get("voix") or "fr_FR-siwis-medium",
            "COZMO_TTS_PITCH": str(options.get("hauteur_voix") or 1.25),
            "COZMO_VITESSE_VOIX": str(options.get("vitesse_voix") or 0.9),
            "COZMO_SSID": ssid,
            "COZMO_PASSWORD": options.get("mot_de_passe") or "",
            "COZMO_WIFI_IFACE": (options.get("interface_wifi") or "").strip(),
            "COZMO_RETOUR_AUTO": "1" if options.get("retour_auto", True) else "0",
            "COZMO_TENSION_RETOUR": str(options.get("tension_retour") or 3.6),
            "COZMO_VEILLE": "1" if options.get("veille", True) else "0",
            "COZMO_VEILLE_ENNUI": "1" if options.get("veille_ennui", True) else "0",
            "COZMO_VEILLE_MINUTES": str(options.get("veille_minutes") or 5),
            "COZMO_VEILLE_METEO": options.get("veille_meteo") or "",
            "COZMO_VEILLE_TEMPERATURE": options.get("veille_temperature") or "",
            "COZMO_VEILLE_PIECE": options.get("veille_piece") or "",
            "COZMO_NUMEROS": str(base / "numeros.json"),
            "COZMO_DRY_RUN": "1" if essai else "0",
            # Réseau interne de Home Assistant seulement : invisible depuis la maison.
            "LISTEN": os.environ.get("LISTEN", "172.30.32.1:8790"),
            "COZMO_ALLOW": os.environ.get("COZMO_ALLOW", "local,172.30.32.0/23"),
        }
    )
    base.mkdir(parents=True, exist_ok=True)
    if not essai:
        try:
            installer_animations(base)
        except Exception as exc:  # noqa: BLE001
            dire(f"Animations indisponibles ({exc}). Voix, visages et déplacements marchent quand même.")
    os.chdir("/app")
    os.execv(sys.executable, [sys.executable, "-m", "companion"])


if __name__ == "__main__":
    main()
