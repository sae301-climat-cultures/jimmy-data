"""Outils partagés par les adaptateurs de fichiers NetCDF (NEX-GDDP, DRIAS)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def calendrier(temps) -> str:
    """Calendrier d'un axe de temps décodé par xarray : 'standard', 'noleap', '360_day'..."""
    valeurs = np.asarray(temps).ravel()
    if valeurs.size == 0:
        return "standard"
    cal = getattr(valeurs[0], "calendar", None)          # objets cftime
    if not cal or cal in ("gregorian", "proleptic_gregorian"):
        return "standard"
    return str(cal)


def dates_reelles(temps) -> pd.Series:
    """Dates du calendrier réel ; NaT pour un jour qui n'existe pas (30 février d'un calendrier 360 jours)."""
    texte = pd.Series(np.asarray(temps).ravel()).astype(str).str[:10]
    return pd.to_datetime(texte, format="%Y-%m-%d", errors="coerce")


def vers_unites_contrat(valeurs, unites: str | None, colonne: str):
    """Convertit vers °C (températures) ou mm/jour (précipitations) d'après l'attribut 'units'.

    Une unité inconnue est une erreur : on ne devine jamais (une erreur d'unité fausserait tout le calcul).
    """
    u = (unites or "").strip().replace(" ", "").replace("**", "").replace("^", "").lower()
    if colonne == "precip":
        if u in ("kgm-2s-1", "kg/m2/s", "kgm-2.s-1", "kg.m-2.s-1"):
            return valeurs * 86400.0
        if u in ("mm/day", "mm/d", "mmd-1", "mm", "kgm-2d-1", "kgm-2day-1", "mm/jour"):
            return valeurs
    else:
        if u in ("k", "kelvin"):
            return valeurs - 273.15
        if u in ("degc", "°c", "c", "celsius", "degreec", "degrees_celsius"):
            return valeurs
    raise ValueError(f"Unité inconnue pour {colonne} : {unites!r}")
