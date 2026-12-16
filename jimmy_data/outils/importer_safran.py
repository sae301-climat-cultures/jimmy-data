"""Climat observé SAFRAN (Météo-France, données SIM quotidiennes) → séries E1, pour la calibration.

Usage :
  python -m jimmy_data.outils.importer_safran --debut 1990 --fin 2025
Entrées, dans <JIMMY_DATA_DIR>/brut/safran/ :
  QUOT_SIM2_<année>.csv.gz et doc/coordonnees_grille_safran_lambert-2-etendu.csv (data.gouv.fr).
Sortie : un stockage séparé, <JIMMY_DATA_DIR>/observations/ (mêmes dossiers series/, catalogue/, meta/),
pour que les observations ne soient jamais prises pour une simulation (ni bilan, ni API, ni catalogue
des projections). Bilan E3 : JIMMY_DATA_DIR=<JIMMY_DATA_DIR>/observations python -m jimmy_data.outils.bilan
Colonnes (documentation SIM_QUOTIDIENNE_parametres) : t_min = TINF_H, t_max = TSUP_H, t_moy = T,
precip = PRELIQ + PRENEI. Les fenêtres horaires diffèrent (min 18 h-18 h, max 6 h-6 h, moyenne 0 h-0 h UTC) :
t_moy peut sortir de [t_min ; t_max]. Rien n'est corrigé.
Licence Ouverte 2.0, source à citer : « Météo-France ».
"""
import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.adaptateurs.drias import id_point
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)

SIMULATION = Simulation("SAFRAN", "SIM2", "OBSERVE")
SOURCES_COLONNES = {"t_min": ["TINF_H"], "t_max": ["TSUP_H"], "t_moy": ["T"], "precip": ["PRELIQ", "PRENEI"]}
LUES = ["LAMBX", "LAMBY", "DATE"] + [c for cs in SOURCES_COLONNES.values() for c in cs]


def lire_coordonnees(chemin: Path) -> pd.DataFrame:
    """Colonnes LAMBX (hm), LAMBY (hm), LAT_DG, LON_DG, avec la virgule décimale."""
    df = pd.read_csv(chemin, sep=";", decimal=",")
    df.columns = [c.split(" ")[0] for c in df.columns]
    return df.set_index(["LAMBX", "LAMBY"])[["LAT_DG", "LON_DG"]]


def lire_annee(chemin: Path, annee: int) -> tuple[list, pd.MultiIndex, dict[str, np.ndarray]]:
    """Une année → (dates, mailles, {variable: tableau jours × mailles}) ; valeur absente = NaN."""
    df = pd.read_csv(chemin, sep=";", usecols=LUES)
    if df.duplicated(["LAMBX", "LAMBY", "DATE"]).any():
        raise ValueError(f"{chemin.name} : des lignes en double (maille, date)")
    jours = [date(annee, 1, 1) + timedelta(days=k) for k in range((date(annee + 1, 1, 1) - date(annee, 1, 1)).days)]
    rang_jour = pd.Index([int(j.strftime("%Y%m%d")) for j in jours]).get_indexer(df["DATE"])
    if (rang_jour < 0).any():
        raise ValueError(f"{chemin.name} : des dates hors de l'année {annee}")
    mailles = pd.MultiIndex.from_frame(df[["LAMBX", "LAMBY"]].drop_duplicates()).sort_values()
    rang_maille = mailles.get_indexer(pd.MultiIndex.from_frame(df[["LAMBX", "LAMBY"]]))
    tableaux = {}
    for variable, colonnes in SOURCES_COLONNES.items():
        valeurs = df[colonnes].sum(axis=1, min_count=len(colonnes)) if len(colonnes) > 1 else df[colonnes[0]]
        t = np.full((len(jours), len(mailles)), np.nan, dtype=np.float32)
        t[rang_jour, rang_maille] = valeurs.to_numpy(np.float32)
        tableaux[variable] = t
    return jours, mailles, tableaux


def importer(brut: Path, stockage: Stockage, debut: int, fin: int) -> tuple[int, int]:
    """Importe les années demandées ; renvoie (points, jours)."""
    coords = lire_coordonnees(brut / "doc" / "coordonnees_grille_safran_lambert-2-etendu.csv")
    dates, blocs, mailles = [], [], None
    for annee in range(debut, fin + 1):
        jours, m, tableaux = lire_annee(brut / f"QUOT_SIM2_{annee}.csv.gz", annee)
        if mailles is None:
            mailles = m
        elif not m.equals(mailles):
            raise ValueError(f"{annee} : les mailles diffèrent de celles de {debut}")
        dates += jours
        blocs.append(tableaux)
        log.info("%d lue : %d jours × %d mailles", annee, len(jours), len(m))
    inconnues = mailles.difference(coords.index)
    if len(inconnues):
        raise ValueError(f"{len(inconnues)} mailles sans coordonnées, dont {list(inconnues[:3])}")
    lieux = coords.loc[mailles]
    ids = [id_point(la, lo) for la, lo in zip(lieux["LAT_DG"], lieux["LON_DG"])]
    if len(set(ids)) != len(ids):
        raise ValueError("Deux mailles donnent le même identifiant de point")
    colonnes = {v: np.concatenate([b.pop(v) for b in blocs]) for v in SOURCES_COLONNES}
    for k, pid in enumerate(ids):
        stockage.ecrire_serie(SIMULATION, pid,
                              pd.DataFrame({"date": dates, **{v: t[:, k] for v, t in colonnes.items()}}))
        if (k + 1) % 1000 == 0:
            log.info("%d / %d points écrits", k + 1, len(ids))
    stockage.enregistrer_points(SIMULATION.source, pd.DataFrame(
        {"id_point": ids, "lat": lieux["LAT_DG"].to_numpy(), "lon": lieux["LON_DG"].to_numpy()}))
    stockage.ecrire_meta(SIMULATION, {"calendrier": "standard", f"annees_{debut}_{fin}": "importées"})
    return len(ids), len(dates)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--debut", type=int, default=1990)
    ap.add_argument("--fin", type=int, default=2025)
    ap.add_argument("--brut", default=str(DONNEES / "brut" / "safran"))
    ap.add_argument("--sortie", default=str(DONNEES / "observations"))
    args = ap.parse_args()
    configurer_logs()
    manquants = [a for a in range(args.debut, args.fin + 1)
                 if not (Path(args.brut) / f"QUOT_SIM2_{a}.csv.gz").exists()]
    if args.fin < args.debut or manquants:
        raise SystemExit(f"Années absentes de {args.brut} : {manquants}")
    points, jours = importer(Path(args.brut), Stockage(args.sortie), args.debut, args.fin)
    log.info("Terminé : %d points, %d jours (%d-%d)", points, jours, args.debut, args.fin)


if __name__ == "__main__":
    main()
