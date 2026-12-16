"""Génère les séries de test `series/Txx.csv` (format E1 du contrat). Déterministe : aucune donnée aléatoire.

    python jimmy_data/tests/jeu_test_moteur/generer_series.py

Toutes les séries : du 2045-03-01 au 2045-06-30, semis le 2045-03-01, un point fictif.
Jour de base : t_min 5, t_max 15, t_moy 10 (donc 10 degrés-jours par jour avec t_base = 0), precip 4 mm.
Chaque cas ne modifie que quelques jours (voir README.md).
"""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from pathlib import Path

ICI = Path(__file__).parent
DEBUT, FIN = date(2045, 3, 1), date(2045, 6, 30)
PLAGES = {"T12": (date(2045, 12, 1), date(2046, 2, 28))}      # cycle d'automne : autre plage
BASE = {"t_min": 5.0, "t_max": 15.0, "t_moy": 10.0, "precip": 4.0}

GEL = {"t_min": -3.0, "t_max": 23.0, "t_moy": 10.0}      # t_moy = 10 : le gel ne décale pas les stades
CHAUD = {"t_min": 12.0, "t_max": 28.0, "t_moy": 20.0}    # 20 degrés-jours : décale la fin du stade (README)
FROID = {"t_min": 0.0, "t_max": 2.0, "t_moy": 1.0}       # 1 degré-jour par jour


def plage(a: str, b: str) -> list[date]:
    d0, d1 = date.fromisoformat(a), date.fromisoformat(b)
    return [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]


def _gel():       return {d: GEL for d in plage("2045-03-03", "2045-03-05")}
def _chaud(n):    return {d: CHAUD for d in plage("2045-03-12", f"2045-03-{11 + n}")}
def _vide(a, b, *v): return {d: {k: None for k in v} for d in plage(a, b)}


# identifiant -> {date: valeurs modifiées}
CAS = {
    "T01": {},
    "T02": _gel(),
    "T03": _chaud(6),
    "T04": _chaud(7),
    "T05": _vide("2045-03-20", "2045-03-21", "t_max"),
    "T06": _vide("2045-03-20", "2045-03-23", "t_max"),
    "T07": {date(2045, 3, 5): {"t_moy": None}, date(2045, 3, 15): {"t_moy": 20.0}},
    # T10 : t_min > t_max un jour de floraison -> jour manquant ; T11 : jour entièrement absent
    "T10": {date(2045, 3, 15): {"t_min": 20.0, "t_max": 10.0, "t_moy": 15.0}},
    "T11": _vide("2045-03-15", "2045-03-15", "t_min", "t_max", "t_moy", "precip"),
    # T12 : cycle d'automne (semis 20/12/2045), t_moy 12 plafonnée à 10 ; 2 jours de gel en janvier sans effet sur t_moy
    "T12": {date(2046, 1, 5): {"t_min": -3.0}, date(2046, 1, 6): {"t_min": -3.0}},
    "T08": {d: FROID for d in plage("2045-03-01", "2045-06-30")},
    # T09 : gel (3 jours en Levée) + 100 mm exactement en Remplissage (10 mm les 10 premiers jours, 0 ensuite)
    "T09": {**_gel(),
            **{d: {"precip": 10.0} for d in plage("2045-04-01", "2045-04-10")},
            **{d: {"precip": 0.0} for d in plage("2045-04-11", "2045-04-30")}},
}


def contenu(identifiant: str) -> str:
    modifs = CAS[identifiant]
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", lineterminator="\n")
    w.writerow(["id_point", "source", "modele", "scenario", "date", "t_min", "t_max", "t_moy", "precip"])
    debut, fin = PLAGES.get(identifiant, (DEBUT, FIN))
    base = {**BASE, "t_min": 2.0, "t_max": 22.0, "t_moy": 12.0} if identifiant == "T12" else BASE
    for d in plage(debut.isoformat(), fin.isoformat()):
        v = {**base, **modifs.get(d, {})}
        w.writerow(["P_48.54_2.66", "OPEN_METEO", "MRI_AGCM3_2_S", "HIGHRESMIP", d.isoformat()]
                   + ["" if v[k] is None else f"{v[k]:.2f}" for k in ("t_min", "t_max", "t_moy", "precip")])
    return sortie.getvalue()


def ecrire(identifiant: str) -> Path:
    chemin = ICI / "series" / f"{identifiant}.csv"
    chemin.parent.mkdir(exist_ok=True)
    chemin.write_text(contenu(identifiant), encoding="utf-8", newline="")
    return chemin


if __name__ == "__main__":
    for cle in CAS:
        print(ecrire(cle).name)
