"""Contrôle qualité commun à toutes les sources : bilan de complétude E3 (contratInterface.md §5).

Règle du contrat : les valeurs de la source ne sont **jamais corrigées**. Le bilan les compte et les décrit,
DATA décide ensuite de leur exploitabilité (seuils 93 % / 86 % de noteConception §6).

Contrôles d'une série sur une période :
  - dates : jours attendus (bissextiles comprises), présents, doublons, lignes hors plage ;
  - variables : part des jours où chacune est renseignée ;
  - cohérence : t_min > t_max, t_moy hors [t_min ; t_max], precip < 0 ;
  - vraisemblance physique : température hors [-60 ; 60] °C ou precip > 500 mm/jour,
    signe presque sûr d'une erreur d'unité (K non converti, kg/m²/s non multiplié par 86 400).
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from jimmy_data.periodes import libelle, plage_periode

VARIABLES = ["t_min", "t_max", "t_moy", "precip"]
COLONNES_E3 = ["id_point", "source", "modele", "scenario", "periode", "n_attendues", "n_presentes",
               "n_doublons", "n_hors_plage", "t_dates", "t_t_min", "t_t_max", "t_t_moy", "t_precip",
               "n_incoherences", "commentaire"]
T_MIN_PLAUSIBLE, T_MAX_PLAUSIBLE = -60.0, 60.0
PRECIP_MAX_PLAUSIBLE = 500.0
MAX_DETAILS = 20
# Écart en dessous duquel deux températures sont égales : bruit de stockage en float32 après la
# conversion K → °C (vu sur DRIAS : t_moy « > » t_max de 1e-5 °C). Ce n'est pas une incohérence.
TOLERANCE_C = 0.01

# Jours absents par construction selon le calendrier du modèle (le bilan les compte comme manquants)
NOTE_CALENDRIER = {
    "noleap": "calendrier sans 29 février : ces jours manquent par construction",
    "365_day": "calendrier sans 29 février : ces jours manquent par construction",
    "360_day": "calendrier de 360 jours : 5 à 6 jours par an manquent par construction",
}


def _motifs(tmin, tmax, tmoy, pr) -> list[str]:
    m = []
    if pd.notna(tmin) and pd.notna(tmax) and tmin > tmax + TOLERANCE_C:
        m.append("t_min > t_max")
    if pd.notna(tmoy) and pd.notna(tmax) and tmoy > tmax + TOLERANCE_C:
        m.append("t_moy > t_max")
    if pd.notna(tmoy) and pd.notna(tmin) and tmoy < tmin - TOLERANCE_C:
        m.append("t_moy < t_min")
    if pd.notna(pr) and pr < 0:
        m.append("precip < 0")
    if any(pd.notna(t) and not (T_MIN_PLAUSIBLE <= t <= T_MAX_PLAUSIBLE) for t in (tmin, tmax, tmoy)):
        m.append(f"température hors [{T_MIN_PLAUSIBLE:g} ; {T_MAX_PLAUSIBLE:g}] °C")
    if pd.notna(pr) and pr > PRECIP_MAX_PLAUSIBLE:
        m.append(f"precip > {PRECIP_MAX_PLAUSIBLE:g} mm")
    return m


def bilan(serie: pd.DataFrame, *, id_point: str, source: str, modele: str, scenario: str,
          annee_debut: int, annee_fin: int, calendrier: str = "standard") -> dict:
    """Bilan E3 d'une série (colonnes date, t_min, t_max, t_moy, precip) sur une période.

    La série peut contenir des doublons et des jours hors période : ils sont comptés puis écartés
    du calcul, sans que la série reçue soit modifiée.
    """
    debut, fin = plage_periode(annee_debut, annee_fin)
    n_attendues = (fin - debut).days + 1

    df = serie.reset_index(drop=True)
    dates = pd.to_datetime(df["date"], errors="coerce").dt.date
    dans_plage = dates.notna() & (dates >= debut) & (dates <= fin)
    n_hors_plage = int((~dans_plage).sum())
    df = df[dans_plage].assign(date=dates[dans_plage])
    doublon = df["date"].duplicated(keep="first")
    n_doublons = int(doublon.sum())
    df = df[~doublon].sort_values("date")
    valeurs = {v: pd.to_numeric(df[v], errors="coerce") for v in VARIABLES}

    def taux(n: int) -> float:
        return round(100 * n / n_attendues, 1)

    # Repérage vectoriel (une comparaison avec NaN est fausse, comme le pd.notna de _motifs),
    # puis description jour par jour des seuls jours signalés : ~100× plus rapide sur la France.
    tmin, tmax, tmoy, pr = (valeurs[v] for v in VARIABLES)
    hors = lambda t: (t < T_MIN_PLAUSIBLE) | (t > T_MAX_PLAUSIBLE)
    suspect = ((tmin > tmax + TOLERANCE_C) | (tmoy > tmax + TOLERANCE_C) | (tmoy < tmin - TOLERANCE_C)
               | (pr < 0) | (pr > PRECIP_MAX_PLAUSIBLE) | hors(tmin) | hors(tmax) | hors(tmoy))
    incoherences = []
    for i in suspect.to_numpy().nonzero()[0]:
        motifs = _motifs(*(valeurs[v].iloc[i] for v in VARIABLES))
        if motifs:
            incoherences.append(f"{df['date'].iloc[i].isoformat()} ({', '.join(motifs)})")

    notes = []
    if calendrier in NOTE_CALENDRIER:
        notes.append(NOTE_CALENDRIER[calendrier])
    notes += incoherences[:MAX_DETAILS]
    commentaire = "; ".join(notes) + (" ; …" if len(incoherences) > MAX_DETAILS else "")

    return {
        "id_point": id_point, "source": source, "modele": modele, "scenario": scenario,
        "periode": libelle(annee_debut, annee_fin),
        "n_attendues": n_attendues, "n_presentes": len(df),
        "n_doublons": n_doublons, "n_hors_plage": n_hors_plage,
        "t_dates": taux(len(df)),
        **{f"t_{v}": taux(int(valeurs[v].notna().sum())) for v in VARIABLES},
        "n_incoherences": len(incoherences),
        "commentaire": commentaire,
    }


def periodes_couvertes(serie: pd.DataFrame, periodes: list[tuple[int, int]],
                        jours_min: int = 365) -> list[tuple[int, int]]:
    """Périodes dont la série couvre au moins une année : pas de bilan à 0 % pour une période jamais téléchargée.

    Une période couverte en partie garde son bilan (t_dates < 100) : c'est à DATA d'en juger.
    """
    dates = pd.to_datetime(serie["date"], errors="coerce").dropna()
    if dates.empty:
        return []
    d0, d1 = dates.min().date(), dates.max().date()
    retenues = []
    for a, b in periodes:
        debut, fin = date(a, 1, 1), date(b, 12, 31)
        if (min(fin, d1) - max(debut, d0)).days + 1 >= jours_min:
            retenues.append((a, b))
    return retenues


def niveau(t: float, calculable_min: float = 93, reserve_min: float = 86) -> str:
    """Lecture rapide d'un taux selon les seuils de param_calcul (stade_calculable_min, stade_reserve_min)."""
    return "CALCULABLE" if t >= calculable_min else "AVEC_RESERVE" if t >= reserve_min else "NON_EVALUABLE"
