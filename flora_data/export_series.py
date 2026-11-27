"""Conversion des réponses Open-Meteo au format d'échange E1 à E3 (contratInterface.md §3 à §5)."""
from __future__ import annotations

import csv
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

from flora_data.adaptateurs.openmeteo_client import VARIABLES

SOURCE = "OPEN_METEO"
SCENARIO = "HIGHRESMIP"
COLONNES_E1 = ["id_point", "source", "modele", "scenario", "date", "t_min", "t_max", "t_moy", "precip"]
CORRESPONDANCE = dict(zip(VARIABLES, ["t_min", "t_max", "t_moy", "precip"]))


def id_point(latitude: float, longitude: float) -> str:
    """Identifiant d'un point de grille : coordonnées renvoyées par la source, 2 décimales."""
    return f"P_{latitude:.2f}_{longitude:.2f}"


def _valeur(v) -> str:
    """Valeur absente = champ vide (jamais NULL, NA ni -999)."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"{float(v):.2f}"


def lignes_e1(reponse: dict, modele: str, source: str = SOURCE, scenario: str = SCENARIO) -> list[dict]:
    """Une ligne par jour, triée par date, sans doublon. Les valeurs ne sont jamais corrigées."""
    daily = reponse["daily"]
    pid = id_point(reponse["latitude"], reponse["longitude"])
    cles = {v: (v if v in daily else f"{v}_{modele}") for v in VARIABLES}
    vues, lignes = set(), []
    for i, jour in enumerate(daily["time"]):
        if jour in vues:
            continue
        vues.add(jour)
        ligne = {"id_point": pid, "source": source, "modele": modele, "scenario": scenario, "date": jour}
        for v, col in CORRESPONDANCE.items():
            ligne[col] = _valeur(daily[cles[v]][i])
        lignes.append(ligne)
    lignes.sort(key=lambda l: l["date"])
    return lignes


def ecrire_csv(chemin: str | Path, lignes: Iterable[dict], colonnes: list[str]) -> None:
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=";", lineterminator="\n")
        w.writeheader()
        w.writerows(lignes)


def nom_fichier_serie(pid: str, modele: str, scenario: str = SCENARIO) -> str:
    return f"serie_{pid}_{modele}_{scenario}.csv"


# ---------------------------------------------------------------- bilan de complétude (E3)
COLONNES_E3 = ["id_point", "source", "modele", "scenario", "periode", "n_attendues", "n_presentes",
               "n_doublons", "n_hors_plage", "t_dates", "t_t_min", "t_t_max", "t_t_moy", "t_precip",
               "n_incoherences", "commentaire"]


def plage_periode(annee_debut: int, annee_fin: int) -> tuple[date, date]:
    """Plage de dates d'une période de campagnes : du 1er juillet précédent au 31 décembre."""
    return date(annee_debut - 1, 7, 1), date(annee_fin, 12, 31)


def bilan_completude(reponse: dict, modele: str, annee_debut: int, annee_fin: int,
                     source: str = SOURCE, scenario: str = SCENARIO) -> dict:
    """Bilan d'une série brute sur une période (contratInterface §5). Ne modifie aucune valeur."""
    debut, fin = plage_periode(annee_debut, annee_fin)
    n_attendues = (fin - debut).days + 1
    daily = reponse["daily"]
    cles = {v: (v if v in daily else f"{v}_{modele}") for v in VARIABLES}

    vus, doublons, hors_plage, presents = set(), 0, 0, []
    for i, jour in enumerate(daily["time"]):
        d = date.fromisoformat(jour)
        if not (debut <= d <= fin):
            hors_plage += 1
            continue
        if jour in vus:
            doublons += 1
            continue
        vus.add(jour)
        presents.append(i)

    def taux(n: int) -> float:
        return round(100 * n / n_attendues, 1)

    renseignes = {col: 0 for col in CORRESPONDANCE.values()}
    incoherences = []
    for i in presents:
        val = {CORRESPONDANCE[v]: daily[cles[v]][i] for v in VARIABLES}
        for col, x in val.items():
            if x is not None:
                renseignes[col] += 1
        tmin, tmax, tmoy, pr = val["t_min"], val["t_max"], val["t_moy"], val["precip"]
        motifs = []
        if tmin is not None and tmax is not None and tmin > tmax:
            motifs.append("t_min > t_max")
        if tmoy is not None and tmax is not None and tmoy > tmax:
            motifs.append("t_moy > t_max")
        if tmoy is not None and tmin is not None and tmoy < tmin:
            motifs.append("t_moy < t_min")
        if pr is not None and pr < 0:
            motifs.append("precip < 0")
        if motifs:
            incoherences.append(f"{daily['time'][i]} ({', '.join(motifs)})")

    return {
        "id_point": id_point(reponse["latitude"], reponse["longitude"]),
        "source": source, "modele": modele, "scenario": scenario,
        "periode": f"{annee_debut}-{annee_fin}",
        "n_attendues": n_attendues, "n_presentes": len(presents),
        "n_doublons": doublons, "n_hors_plage": hors_plage,
        "t_dates": taux(len(presents)),
        "t_t_min": taux(renseignes["t_min"]), "t_t_max": taux(renseignes["t_max"]),
        "t_t_moy": taux(renseignes["t_moy"]), "t_precip": taux(renseignes["precip"]),
        "n_incoherences": len(incoherences),
        "commentaire": "; ".join(incoherences[:20]) + (" ; …" if len(incoherences) > 20 else ""),
    }


def jours(debut: date, fin: date) -> list[str]:
    """Utilitaire de test : toutes les dates ISO entre deux bornes incluses."""
    return [(debut + timedelta(days=k)).isoformat() for k in range((fin - debut).days + 1)]
