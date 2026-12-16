"""Éléments partagés par les outils en ligne de commande."""
import logging
import os
from pathlib import Path

# Racine des données : la même que le stockage Parquet (montée sur /data dans Docker)
DONNEES = Path(os.environ.get("JIMMY_DATA_DIR", "data"))

# Zones d'import des sources sur fichiers (degrés, longitudes en -180..180)
ZONES = {
    "france": {"sud": 41.0, "nord": 51.5, "ouest": -5.5, "est": 10.0},
    "77": {"sud": 48.1, "nord": 49.2, "ouest": 2.35, "est": 3.6},     # Seine-et-Marne, pour un premier essai
}


def charger_env(fichier: str = ".env") -> None:
    """Lit un .env minimal (CLE=valeur) sans dépendance ; n'écrase pas les variables déjà définies."""
    p = Path(fichier)
    if not p.exists():
        return
    for ligne in p.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle, val = ligne.split("=", 1)
            os.environ.setdefault(cle.strip(), val.strip())


def configurer_logs() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
