"""Rattachement des communes aux points de grille, source par source (contratInterface.md §4, E2).

Chaque source a sa propre grille : une commune a donc un point par source
(table de rattachement commune × source → point, et non une seule colonne id_point).
  - sources sur fichiers (NEX-GDDP, DRIAS) : point du catalogue le plus proche du centre de la commune ;
  - Open-Meteo : l'API dit elle-même quel point elle utilise (voir outils/rattacher_communes.py).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import requests

URL_COMMUNES = "https://geo.api.gouv.fr/departements/{dept}/communes"
# France métropolitaine (la zone « france » des imports NEX et DRIAS) : 01 à 95, Corse en 2A et 2B
DEPARTEMENTS_METROPOLE = [f"{n:02d}" for n in range(1, 96) if n != 20] + ["2A", "2B"]
RAYON_TERRE_KM = 6371.0
DISTANCE_ALERTE_KM = {"OPEN_METEO": 7, "NEX_GDDP": 20, "DRIAS": 6, "SAFRAN": 6}   # ≈ demi-diagonale d'une maille


def distance_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAYON_TERRE_KM * math.asin(math.sqrt(a))


def communes_du_departement(dept: str) -> list[dict]:
    """Communes d'un département depuis geo.api.gouv.fr (nom, code INSEE, centre)."""
    if not dept.isalnum() or len(dept) > 3:
        raise ValueError(f"Code département invalide : {dept}")
    r = requests.get(URL_COMMUNES.format(dept=dept),
                     params={"fields": "nom,code,centre,codeDepartement", "format": "json"}, timeout=30)
    r.raise_for_status()
    return r.json()


def departements(codes: list[str]) -> list[str]:
    """Liste des départements demandés ; « france » vaut tous les départements de métropole."""
    vus: list[str] = []
    for c in codes:
        for d in (DEPARTEMENTS_METROPOLE if c.lower() == "france" else [c.upper()]):
            if d not in vus:
                vus.append(d)
    return vus


def plus_proches(communes: list[dict], points: pd.DataFrame, source: str) -> list[dict]:
    """Rattache chaque commune au point du catalogue le plus proche de son centre (lignes E2)."""
    points = points[np.isfinite(points["lat"].astype(float)) & np.isfinite(points["lon"].astype(float))]
    if points.empty:
        raise ValueError(f"Aucun point pour {source} : importer la source avant de rattacher les communes")
    plat, plon = np.radians(points["lat"].to_numpy(float)), np.radians(points["lon"].to_numpy(float))
    lignes = []
    for c in communes:
        lon_c, lat_c = c["centre"]["coordinates"]
        la, lo = math.radians(lat_c), math.radians(lon_c)
        a = np.sin((plat - la) / 2) ** 2 + np.cos(la) * np.cos(plat) * np.sin((plon - lo) / 2) ** 2
        d = 2 * RAYON_TERRE_KM * np.arcsin(np.sqrt(a))
        i = int(np.argmin(d))
        lignes.append({
            "code_insee": c["code"], "nom": c["nom"], "code_dept": c["codeDepartement"],
            "lat_centre": round(lat_c, 4), "lon_centre": round(lon_c, 4), "source": source,
            "id_point": points["id_point"].iloc[i], "distance_km": round(float(d[i]), 2),
        })
    return sorted(lignes, key=lambda l: l["code_insee"])


def lignes_points(points: pd.DataFrame, ids: set[str], source: str) -> list[dict]:
    """Lignes E2 point_grille.csv pour les points utilisés."""
    p = points[points["id_point"].isin(ids)].sort_values("id_point")
    return [{"id_point": r.id_point, "source": source, "lat_api": round(float(r.lat), 4),
             "lon_api": round(float(r.lon), 4),
             "altitude_m": "" if pd.isna(r.altitude_m) else round(float(r.altitude_m), 1)}
            for r in p.itertuples()]
