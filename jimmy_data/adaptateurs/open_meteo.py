"""Adaptateur Open-Meteo Climate : réponses de l'API → séries E1 (CSV et stockage Parquet) et bilan E3.

Le client HTTP (cache, nouveaux essais, quota) est dans openmeteo_client.py.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd

from jimmy_data import qualite
from jimmy_data.adaptateurs.openmeteo_client import VARIABLES
from jimmy_data.stockage import Simulation, Stockage

SOURCE = "OPEN_METEO"
SCENARIO = "HIGHRESMIP"
MODELES = ["CMCC_CM2_VHR4", "FGOALS_f3_H", "HiRAM_SIT_HR", "MRI_AGCM3_2_S",
           "EC_Earth3P_HR", "MPI_ESM1_2_XR", "NICAM16_8S"]
DEBUT_SERIE = "1990-07-01"     # 1er juillet précédant la première campagne (1991)
FIN_SERIE = "2050-12-31"       # dernière date servie, vérifiée le 27/11/2026 (verifier_couverture, T14)
# Modèles qui s'arrêtent avant FIN_SERIE (T14) : au-delà, l'API renvoie des valeurs vides
FIN_MODELE = {"EC_Earth3P_HR": "2050-01-01"}


def fin_serie(modele: str, fin: str = FIN_SERIE) -> str:
    """Dernière date à demander pour ce modèle (dates ISO : la comparaison de chaînes suffit)."""
    return min(fin, FIN_MODELE.get(modele, fin))
CORRESPONDANCE = dict(zip(VARIABLES, qualite.VARIABLES))


def id_point(latitude: float, longitude: float) -> str:
    """Identifiant d'un point de grille : coordonnées renvoyées par la source, 2 décimales (grille ≈ 0,1°)."""
    return f"P_{latitude:.2f}_{longitude:.2f}"


def _cles(daily: dict, modele: str) -> dict:
    """Avec plusieurs modèles, l'API suffixe les variables : temperature_2m_min_MRI_AGCM3_2_S."""
    return {v: (v if v in daily else f"{v}_{modele}") for v in VARIABLES}


def tableau(reponse: dict, modele: str) -> pd.DataFrame:
    """Réponse brute → DataFrame date, t_min, t_max, t_moy, precip, sans aucun nettoyage (doublons compris)."""
    daily = reponse["daily"]
    cles = _cles(daily, modele)
    df = pd.DataFrame({"date": daily["time"]})
    for v, col in CORRESPONDANCE.items():
        df[col] = pd.to_numeric(pd.Series(daily[cles[v]], dtype="object"), errors="coerce")
    return df


def _valeur(v) -> str:
    """Valeur absente = champ vide (jamais NULL, NA ni -999)."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"{float(v):.2f}"


def lignes_e1(reponse: dict, modele: str, source: str = SOURCE, scenario: str = SCENARIO) -> list[dict]:
    """Une ligne par jour, triée par date, sans doublon. Les valeurs ne sont jamais corrigées."""
    pid = id_point(reponse["latitude"], reponse["longitude"])
    df = tableau(reponse, modele).drop_duplicates("date", keep="first").sort_values("date")
    return [{"id_point": pid, "source": source, "modele": modele, "scenario": scenario, "date": r["date"],
             **{c: _valeur(r[c]) for c in qualite.VARIABLES}} for _, r in df.iterrows()]


def nom_fichier_serie(pid: str, modele: str, scenario: str = SCENARIO) -> str:
    return f"serie_{pid}_{modele}_{scenario}.csv"


def bilan_completude(reponse: dict, modele: str, annee_debut: int, annee_fin: int,
                     source: str = SOURCE, scenario: str = SCENARIO) -> dict:
    """Bilan E3 de la réponse brute (doublons et jours hors plage compris), par le contrôle commun."""
    return qualite.bilan(tableau(reponse, modele), id_point=id_point(reponse["latitude"], reponse["longitude"]),
                         source=source, modele=modele, scenario=scenario,
                         annee_debut=annee_debut, annee_fin=annee_fin)


def importer_reponse(stockage: Stockage, reponse: dict, modele: str) -> str:
    """Écrit la série dans le stockage Parquet (servie ensuite par l'API) ; renvoie l'id_point."""
    pid = id_point(reponse["latitude"], reponse["longitude"])
    serie = tableau(reponse, modele).drop_duplicates("date", keep="first")
    sim = Simulation(SOURCE, modele, SCENARIO)
    stockage.ecrire_serie(sim, pid, serie)
    stockage.enregistrer_points(SOURCE, pd.DataFrame(
        [{"id_point": pid, "lat": reponse["latitude"], "lon": reponse["longitude"],
          "altitude_m": reponse.get("elevation")}]))
    stockage.ecrire_meta(sim, {"calendrier": "standard"})
    return pid


def jours(debut: date, fin: date) -> list[str]:
    """Utilitaire de test : toutes les dates ISO entre deux bornes incluses."""
    return [(debut + timedelta(days=k)).isoformat() for k in range((fin - debut).days + 1)]
