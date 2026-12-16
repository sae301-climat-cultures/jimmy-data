"""Stockage normalisé des séries : un fichier Parquet par point × simulation.

Arborescence (sous JIMMY_DATA_DIR) :
    series/<source>/<scenario>/<modele>/<id_point>.parquet   colonnes date, t_min, t_max, t_moy, precip
    catalogue/points_<source>.parquet                         id_point, lat, lon, altitude_m
    meta/<source>/<scenario>/<modele>.json                    calendrier, import, anomalies écartées
    bilans/<source>/<scenario>/<modele>.parquet               bilan de complétude E3 (qualite.py)
Une simulation = source × modèle × scénario (R8 : jamais mélangées).
"""
from __future__ import annotations

import json
import os
import threading
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

COLONNES = ["date", "t_min", "t_max", "t_moy", "precip"]
COLONNES_POINTS = ["id_point", "lat", "lon", "altitude_m"]
_SEGMENT = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")     # aucun séparateur de chemin possible


def _segment(valeur: str) -> str:
    if not _SEGMENT.match(valeur) or valeur in {".", ".."}:
        raise ValueError(f"Identifiant invalide : {valeur!r}")
    return valeur


def _ecrire_parquet(df: pd.DataFrame, chemin: Path) -> None:
    """Écriture atomique : un arrêt pendant l'écriture laisse l'ancien fichier intact."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    # Nom temporaire propre au processus et au fil : plusieurs imports en parallèle (un conteneur par
    # modèle) peuvent réécrire le même catalogue de points sans se voler le fichier temporaire.
    tmp = chemin.with_name(f"{chemin.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        df.to_parquet(tmp, index=False)
        os.replace(tmp, chemin)
    finally:
        if tmp.exists():
            tmp.unlink()


@dataclass(frozen=True, order=True)
class Simulation:
    source: str
    modele: str
    scenario: str


class Stockage:
    def __init__(self, racine: str | os.PathLike | None = None):
        self.racine = Path(racine or os.environ.get("JIMMY_DATA_DIR", "data"))

    # ---------------------------------------------------------------- chemins
    def _chemin_serie(self, sim: Simulation, id_point: str) -> Path:
        return (self.racine / "series" / _segment(sim.source) / _segment(sim.scenario)
                / _segment(sim.modele) / f"{_segment(id_point)}.parquet")

    def _chemin_points(self, source: str) -> Path:
        return self.racine / "catalogue" / f"points_{_segment(source)}.parquet"

    def _chemin_sim(self, dossier: str, sim: Simulation, extension: str) -> Path:
        return (self.racine / dossier / _segment(sim.source) / _segment(sim.scenario)
                / f"{_segment(sim.modele)}{extension}")

    # ---------------------------------------------------------------- écriture
    def ecrire_serie(self, sim: Simulation, id_point: str, serie: pd.DataFrame) -> None:
        """Ajoute ou remplace des jours d'une série (fusion par date, la nouvelle valeur l'emporte)."""
        manquantes = set(COLONNES) - set(serie.columns)
        if manquantes:
            raise ValueError(f"Colonnes manquantes : {sorted(manquantes)}")
        neuve = serie[COLONNES].copy()
        neuve["date"] = pd.to_datetime(neuve["date"]).dt.date
        chemin = self._chemin_serie(sim, id_point)
        if chemin.exists():
            ancienne = pd.read_parquet(chemin)
            neuve = pd.concat([ancienne[~ancienne["date"].isin(set(neuve["date"]))], neuve])
        neuve = neuve.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
        _ecrire_parquet(neuve, chemin)

    def enregistrer_points(self, source: str, points: pd.DataFrame) -> None:
        chemin = self._chemin_points(source)
        points = points.copy()
        if "altitude_m" not in points:
            points["altitude_m"] = float("nan")
        points["altitude_m"] = pd.to_numeric(points["altitude_m"], errors="coerce")
        if chemin.exists():
            points = pd.concat([self.points(source), points]).drop_duplicates("id_point", keep="last")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        _ecrire_parquet(points[COLONNES_POINTS].sort_values("id_point"), chemin)

    def remplacer_points(self, source: str, points: pd.DataFrame) -> None:
        """Réécrit tout le catalogue de la source (enregistrer_points, lui, ne fait qu'ajouter)."""
        _ecrire_parquet(points[COLONNES_POINTS].sort_values("id_point"), self._chemin_points(source))

    def ecrire_meta(self, sim: Simulation, infos: dict) -> None:
        """Complète les métadonnées d'une simulation (les clés existantes sont mises à jour)."""
        chemin = self._chemin_sim("meta", sim, ".json")
        meta = {**self.meta(sim), **infos}
        chemin.parent.mkdir(parents=True, exist_ok=True)
        tmp = chemin.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, chemin)

    def ecrire_bilans(self, sim: Simulation, bilans: pd.DataFrame) -> None:
        """Remplace le bilan E3 d'une simulation (recalculé en entier à chaque fois)."""
        _ecrire_parquet(bilans.reset_index(drop=True), self._chemin_sim("bilans", sim, ".parquet"))

    # ---------------------------------------------------------------- lecture
    def simulations(self) -> list[Simulation]:
        base = self.racine / "series"
        if not base.exists():
            return []
        return sorted(Simulation(s.name, m.name, sc.name)
                      for s in base.iterdir() if s.is_dir()
                      for sc in s.iterdir() if sc.is_dir()
                      for m in sc.iterdir() if m.is_dir())

    def points(self, source: str) -> pd.DataFrame:
        chemin = self._chemin_points(source)
        if not chemin.exists():
            return pd.DataFrame(columns=COLONNES_POINTS)
        df = pd.read_parquet(chemin)
        if "altitude_m" not in df:                    # catalogues écrits avant l'ajout de l'altitude
            df["altitude_m"] = float("nan")
        return df[COLONNES_POINTS]

    def points_de(self, sim: Simulation) -> list[str]:
        """Points qui ont une série dans cette simulation."""
        dossier = self.racine / "series" / _segment(sim.source) / _segment(sim.scenario) / _segment(sim.modele)
        return sorted(p.stem for p in dossier.glob("*.parquet")) if dossier.exists() else []

    def meta(self, sim: Simulation) -> dict:
        chemin = self._chemin_sim("meta", sim, ".json")
        return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}

    def bilans(self, sim: Simulation) -> pd.DataFrame:
        chemin = self._chemin_sim("bilans", sim, ".parquet")
        return pd.read_parquet(chemin) if chemin.exists() else pd.DataFrame()

    def lire_serie(self, sim: Simulation, id_point: str, debut=None, fin=None) -> pd.DataFrame:
        chemin = self._chemin_serie(sim, id_point)
        if not chemin.exists():
            raise FileNotFoundError(f"Pas de série pour {sim} au point {id_point}")
        df = pd.read_parquet(chemin)
        if debut is not None:
            df = df[df["date"] >= pd.Timestamp(debut).date()]
        if fin is not None:
            df = df[df["date"] <= pd.Timestamp(fin).date()]
        return df.reset_index(drop=True)

    def serie_e1(self, sim: Simulation, id_point: str, debut=None, fin=None) -> pd.DataFrame:
        """Série au format E1 complet (avec id_point, source, modele, scenario)."""
        df = self.lire_serie(sim, id_point, debut, fin)
        df.insert(0, "scenario", sim.scenario)
        df.insert(0, "modele", sim.modele)
        df.insert(0, "source", sim.source)
        df.insert(0, "id_point", id_point)
        return df[["id_point", "source", "modele", "scenario"] + COLONNES]
