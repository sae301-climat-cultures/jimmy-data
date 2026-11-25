"""Stockage normalisé des séries : un fichier Parquet par point × simulation.

Arborescence (sous FLORA_DATA_DIR) :
    series/<source>/<scenario>/<modele>/<id_point>.parquet   colonnes date, t_min, t_max, t_moy, precip
    catalogue/points_<source>.parquet                         id_point, lat, lon
Une simulation = source × modèle × scénario (R8 : jamais mélangées).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

COLONNES = ["date", "t_min", "t_max", "t_moy", "precip"]
_SEGMENT = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")     # aucun séparateur de chemin possible


def _segment(valeur: str) -> str:
    if not _SEGMENT.match(valeur) or valeur in {".", ".."}:
        raise ValueError(f"Identifiant invalide : {valeur!r}")
    return valeur


@dataclass(frozen=True)
class Simulation:
    source: str
    modele: str
    scenario: str


class Stockage:
    def __init__(self, racine: str | os.PathLike | None = None):
        self.racine = Path(racine or os.environ.get("FLORA_DATA_DIR", "data"))

    # ---------------------------------------------------------------- chemins
    def _chemin_serie(self, sim: Simulation, id_point: str) -> Path:
        return (self.racine / "series" / _segment(sim.source) / _segment(sim.scenario)
                / _segment(sim.modele) / f"{_segment(id_point)}.parquet")

    def _chemin_points(self, source: str) -> Path:
        return self.racine / "catalogue" / f"points_{_segment(source)}.parquet"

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
        chemin.parent.mkdir(parents=True, exist_ok=True)
        tmp = chemin.with_suffix(".tmp")
        neuve.to_parquet(tmp, index=False)
        os.replace(tmp, chemin)                                  # écriture atomique

    def enregistrer_points(self, source: str, points: pd.DataFrame) -> None:
        chemin = self._chemin_points(source)
        if chemin.exists():
            points = pd.concat([pd.read_parquet(chemin), points]).drop_duplicates("id_point", keep="last")
        chemin.parent.mkdir(parents=True, exist_ok=True)
        points[["id_point", "lat", "lon"]].sort_values("id_point").to_parquet(chemin, index=False)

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
        return pd.read_parquet(chemin) if chemin.exists() else pd.DataFrame(columns=["id_point", "lat", "lon"])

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
