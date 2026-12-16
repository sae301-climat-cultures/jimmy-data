"""Écriture des fichiers d'échange CSV (contratInterface.md) : séparateur ;, décimale ., valeur absente = champ vide."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from jimmy_data.qualite import COLONNES_E3  # noqa: F401  (réexporté : E3)

COLONNES_E1 = ["id_point", "source", "modele", "scenario", "date", "t_min", "t_max", "t_moy", "precip"]
COLONNES_E2_POINTS = ["id_point", "source", "lat_api", "lon_api", "altitude_m"]
COLONNES_E2_COMMUNES = ["code_insee", "nom", "code_dept", "lat_centre", "lon_centre", "source", "id_point",
                        "distance_km"]


def ecrire_csv(chemin: str | Path, lignes: Iterable[dict], colonnes: list[str]) -> None:
    """Écriture atomique : un arrêt en cours d'écriture ne laisse jamais de fichier tronqué."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=";", lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)
    tmp.replace(chemin)
