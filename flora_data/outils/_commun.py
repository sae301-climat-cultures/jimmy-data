"""Éléments partagés par les outils en ligne de commande."""
import logging
import os
from pathlib import Path

MODELES = ["CMCC_CM2_VHR4", "FGOALS_f3_H", "HiRAM_SIT_HR", "MRI_AGCM3_2_S",
           "EC_Earth3P_HR", "MPI_ESM1_2_XR", "NICAM16_8S"]
DEBUT_SERIE = "1990-07-01"     # 1er juillet précédant la première campagne (1991)
FIN_SERIE = "2050-12-31"       # à confirmer avec verifier_couverture (T14)
# Racine des données : la même que le stockage Parquet (montée sur /data dans Docker)
DONNEES = Path(os.environ.get("FLORA_DATA_DIR", "data"))
PERIODES = [(1991, 2020), (2021, 2050), (2011, 2020), (2021, 2030), (2031, 2040), (2041, 2050)]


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
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
