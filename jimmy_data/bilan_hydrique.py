"""Bilan hydrique journalier d'une culture (décision B8 du 04/12/2026), d'après FAO-56 (Allen et al., 1998).

Rien ici n'est encore branché sur le moteur : les seuils de stress par stade restent à sourcer
(`points-ouverts.md` §1 ter). Ce module calcule, jour par jour, ce dont une règle d'eau aura besoin :

- ETo, évapotranspiration de référence, par Hargreaves (FAO-56 éq. 52), seule formule possible avec t_min,
  t_max et t_moy (Open-Meteo ne fournit ici ni rayonnement, ni vent, ni humidité) ;
- Ra, rayonnement extraterrestre (FAO-56 éq. 21 à 25), selon la latitude et le jour de l'année ;
- un réservoir : la réserve utile RU (mm), un épuisement Dr, et la pluie entière comptée comme efficace
  (hypothèse ; pas de ruissellement, pas de remontée capillaire) ;
- Ks (FAO-56 éq. 84) : 1 tant que l'épuisement reste sous la réserve facilement utilisable p x RU, puis
  décroissant jusqu'à 0 à RU vide. Ks = ETR / ETM, la « satisfaction des besoins en eau ».

Hypothèses à relire (DATA) : réservoir plein au semis ; Kc constant par stade, sans interpolation entre
Kc ini, mi et fin ; RU de la carte des sols (`AWCr_mm_0_200.tif`, 0 à 200 cm) prise pour la zone racinaire.
"""
from __future__ import annotations

import numpy as np

GSC = 0.0820                 # constante solaire, MJ m-2 min-1 (FAO-56 éq. 21)
MJ_EN_MM = 0.408             # 1 MJ m-2 j-1 évapore 0,408 mm (FAO-56 éq. 20)


def rayonnement_extraterrestre(latitude_deg: float, jour_annee: np.ndarray) -> np.ndarray:
    """Ra en mm/j d'eau évaporée (FAO-56 éq. 21, 23, 24, 25, puis × 0,408)."""
    j = np.asarray(jour_annee, dtype=float)
    phi = np.radians(latitude_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    delta = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    ra = 24 * 60 / np.pi * GSC * dr * (ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))
    return MJ_EN_MM * ra


def eto_hargreaves(t_min, t_max, t_moy, ra_mm) -> np.ndarray:
    """ETo = 0,0023 (Tmoy + 17,8) (Tmax - Tmin)^0,5 Ra (FAO-56 éq. 52), en mm/j, jamais négative."""
    ecart = np.clip(np.asarray(t_max, float) - np.asarray(t_min, float), 0, None)
    return np.clip(0.0023 * (np.asarray(t_moy, float) + 17.8) * np.sqrt(ecart) * ra_mm, 0, None)


def bilan(pluie, eto, kc, ru_mm: float, p: float, depletion_initiale: float = 0.0):
    """Réservoir journalier (FAO-56 éq. 85, sans ruissellement ni drainage au-delà de la RU).

    pluie, eto, kc : tableaux de même longueur (un jour par case, depuis le lendemain du semis).
    Renvoie (ks, etr, etm, depletion) par jour. Un jour sans donnée (NaN) donne ks = NaN et laisse le
    réservoir inchangé : le moteur le comptera comme manquant, comme pour la température.
    """
    n = len(pluie)
    ks = np.full(n, np.nan)
    etr = np.full(n, np.nan)
    etm = np.full(n, np.nan)
    dep = np.full(n, np.nan)
    raw = p * ru_mm
    d = depletion_initiale
    for i in range(n):
        if np.isnan(pluie[i]) or np.isnan(eto[i]) or np.isnan(kc[i]):
            dep[i] = d
            continue
        m = kc[i] * eto[i]
        k = 1.0 if d <= raw else max(0.0, (ru_mm - d) / (ru_mm - raw)) if ru_mm > raw else 0.0
        d = min(ru_mm, max(0.0, d - pluie[i] + k * m))
        ks[i], etr[i], etm[i], dep[i] = k, k * m, m, d
    return ks, etr, etm, dep
