"""Route /v1/climate : la même interface que l'API Climate d'Open-Meteo, servie depuis nos séries.

Un client écrit pour https://climate-api.open-meteo.com/v1/climate fonctionne en changeant
seulement l'adresse : mêmes paramètres (latitude, longitude, start_date, end_date, models, daily),
même forme de réponse (daily.time + une liste par variable, suffixée par le modèle quand
plusieurs modèles sont demandés), mêmes erreurs ({"error": true, "reason": ...}, HTTP 400).

Différences, voulues :
- les valeurs viennent de notre stock (Parquet), pas d'un appel à Open-Meteo : aucun quota ;
- le point rendu est le point de notre grille le plus proche qui a une série (au plus
  DISTANCE_MAX_KM) ; la réponse donne aussi id_point, distance_km, source et scenario ;
- deux paramètres en plus : source (OPEN_METEO par défaut, ou DRIAS, NEX_GDDP) et scenario
  (facultatif quand le modèle n'a qu'un scénario, obligatoire pour DRIAS) ;
- timezone, cell_selection et disable_bias_correction sont acceptés et sans effet : nos séries
  sont déjà journalières, sur des mailles terrestres, avec la correction de la source.
"""
from __future__ import annotations

import math
import time
from datetime import date

import numpy as np
import pandas as pd
from flask import jsonify


# Variables Open-Meteo → colonnes du contrat E1
VARIABLES = {
    "temperature_2m_min": "t_min",
    "temperature_2m_max": "t_max",
    "temperature_2m_mean": "t_moy",
    "precipitation_sum": "precip",
}
UNITES = {"temperature_2m_min": "°C", "temperature_2m_max": "°C",
          "temperature_2m_mean": "°C", "precipitation_sum": "mm"}
DISTANCE_MAX_KM = 15.0
DATE_MIN, DATE_MAX = date(1950, 1, 1), date(2100, 12, 31)


def _refus(raison: str):
    return jsonify({"error": True, "reason": raison}), 400


def distances_km(lats, lons, lat: float, lon: float) -> np.ndarray:
    """Distance orthodromique (haversine), en km, de (lat, lon) à chaque point."""
    p1, p2 = np.radians(lat), np.radians(np.asarray(lats, dtype=float))
    dphi = p2 - p1
    dl = np.radians(np.asarray(lons, dtype=float) - lon)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def _valeurs(serie: pd.Series) -> list:
    return [None if pd.isna(v) else round(float(v), 2) for v in serie]


def repondre(args, sto, points_avec_series):
    t0 = time.perf_counter()
    try:
        lat, lon = float(args["latitude"]), float(args["longitude"])
    except (KeyError, ValueError):
        return _refus("Parameters 'latitude' and 'longitude' are required and must be numbers.")
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return _refus("Latitude must be in range of -90 to 90°, longitude in range of -180 to 180°.")
    try:
        debut, fin = date.fromisoformat(args["start_date"]), date.fromisoformat(args["end_date"])
    except (KeyError, ValueError):
        return _refus("Parameters 'start_date' and 'end_date' are required (yyyy-mm-dd).")
    if fin < debut or debut < DATE_MIN or fin > DATE_MAX:
        return _refus(f"Dates must be between {DATE_MIN} and {DATE_MAX}, start_date before end_date.")

    daily = [v for v in args.get("daily", "").split(",") if v]
    if not daily:
        return _refus("Parameter 'daily' is required.")
    inconnues = [v for v in daily if v not in VARIABLES]
    if inconnues:
        return _refus(f"Unknown daily variable(s): {', '.join(inconnues)}. "
                      f"Available: {', '.join(VARIABLES)}.")
    modeles = [m for m in args.get("models", "").split(",") if m]
    if not modeles:
        return _refus("Parameter 'models' is required.")

    source = args.get("source", "OPEN_METEO")
    scenario = args.get("scenario")
    catalogue = sto.simulations()
    sims = []
    for m in modeles:
        possibles = [s for s in catalogue if s.source == source and s.modele == m
                     and (scenario is None or s.scenario == scenario)]
        if not possibles:
            return _refus(f"Unknown model '{m}' for source {source}"
                          + (f" and scenario {scenario}." if scenario else "."))
        if len(possibles) > 1:
            return _refus(f"Model '{m}' has several scenarios "
                          f"({', '.join(s.scenario for s in possibles)}): set 'scenario'.")
        sims.append(possibles[0])

    # Point commun à tous les modèles demandés, le plus proche
    pts = points_avec_series(sims[0])
    for s in sims[1:]:
        pts = pts[pts["id_point"].isin(set(points_avec_series(s)["id_point"]))]
    if pts.empty:
        return _refus("No data for this location.")
    d = distances_km(pts["lat"], pts["lon"], lat, lon)
    i = int(np.argmin(d))
    if d[i] > DISTANCE_MAX_KM:
        return _refus(f"No data for this location (nearest grid point at {d[i]:.1f} km).")
    point = pts.iloc[i]

    jours = pd.date_range(debut, fin, freq="D").date
    sortie = {"time": [j.isoformat() for j in jours]}
    for sim in sims:
        serie = sto.lire_serie(sim, point["id_point"], debut, fin).drop_duplicates("date").set_index("date")
        serie = serie.reindex(jours)                     # jour absent du stock : null, comme Open-Meteo
        for v in daily:
            cle = v if len(sims) == 1 else f"{v}_{sim.modele}"
            sortie[cle] = _valeurs(serie[VARIABLES[v]])

    altitude = point.get("altitude_m")
    return jsonify({
        "latitude": float(point["lat"]),
        "longitude": float(point["lon"]),
        "elevation": None if altitude is None or pd.isna(altitude) else float(altitude),
        "generationtime_ms": round((time.perf_counter() - t0) * 1000, 3),
        "utc_offset_seconds": 0,
        "timezone": args.get("timezone", "GMT"),
        "timezone_abbreviation": "GMT",
        "daily_units": {"time": "iso8601", **{v: UNITES[v] for v in daily}},
        "daily": sortie,
        # En plus d'Open-Meteo : d'où viennent les valeurs
        "id_point": point["id_point"],
        "distance_km": round(float(d[i]), 2),
        "source": source,
        "scenario": sims[0].scenario if len({s.scenario for s in sims}) == 1 else None,
    })


