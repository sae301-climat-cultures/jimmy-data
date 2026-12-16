"""Calage : variables d'eau quotidiennes par département, lues dans les fichiers bruts SAFRAN-ISBA (1990-2025).

Usage : python -m jimmy_data.outils.preparer_calage_eau [--debut 1990 --fin 2025]
Entrées, dans <JIMMY_DATA_DIR> : brut/safran/QUOT_SIM2_<année>.csv.gz et doc/coordonnees_grille_safran_lambert-2-etendu.csv,
reference/SAFRAN/france/commune_point.csv (rattachement des communes aux points de grille, comme preparer_calage).
Sortie : reference/calage/eau_departement_quotidien.parquet : code_dept, date, etp, swi, drainage, ruissellement,
wg_racine, moyennes des mailles des communes du département (pondérées par le nombre de communes).
  etp : évapotranspiration potentielle (mm) ; swi : indice d'humidité du sol (0-1+) ; drainage et ruissellement :
  DRAINC, RUNC (mm) ; wg_racine : humidité volumique de la zone racinaire.
Une moyenne sur un département lisse les extrêmes (comme pour la température).
"""
import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.adaptateurs.drias import id_point
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.importer_safran import lire_coordonnees

log = logging.getLogger(__name__)
COLONNES = {"ETP": "etp", "SWI": "swi", "DRAINC": "drainage", "RUNC": "ruissellement", "WG_RACINE": "wg_racine",
            "SSWI_10J": "sswi"}


def poids_departements(racine: Path) -> tuple[list[str], dict[str, int], np.ndarray]:
    communes = pd.read_csv(racine / "reference" / "SAFRAN" / "france" / "commune_point.csv", sep=";",
                           dtype={"code_dept": str})
    m = communes.groupby(["code_dept", "id_point"]).size().unstack(fill_value=0)
    return list(m.index), {pid: k for k, pid in enumerate(m.columns)}, m.to_numpy(float)


def annee(chemin: Path, an: int, coords: pd.DataFrame, rang_id: dict[str, int], poids: np.ndarray,
          depts: list[str]) -> pd.DataFrame:
    df = pd.read_csv(chemin, sep=";", usecols=["LAMBX", "LAMBY", "DATE", *COLONNES])
    jours = [date(an, 1, 1) + timedelta(days=k) for k in range((date(an + 1, 1, 1) - date(an, 1, 1)).days)]
    rang_jour = pd.Index([int(j.strftime("%Y%m%d")) for j in jours]).get_indexer(df["DATE"])
    if (rang_jour < 0).any():
        raise ValueError(f"{chemin.name} : des dates hors de l'année {an}")
    mailles = pd.MultiIndex.from_frame(df[["LAMBX", "LAMBY"]].drop_duplicates()).sort_values()
    rang_maille = mailles.get_indexer(pd.MultiIndex.from_frame(df[["LAMBX", "LAMBY"]]))
    lieux = coords.loc[mailles]
    ids = [id_point(la, lo) for la, lo in zip(lieux["LAT_DG"], lieux["LON_DG"])]
    # Matrice d et mailles : poids du département pour la maille (0 si le point n'est rattaché à aucune commune)
    p = np.zeros((len(depts), len(mailles)))
    for k, pid in enumerate(ids):
        if pid in rang_id:
            p[:, k] = poids[:, rang_id[pid]]
    sortie = {"code_dept": np.tile(depts, len(jours)), "date": np.repeat(pd.to_datetime(jours), len(depts))}
    for src, nom in COLONNES.items():
        t = np.full((len(jours), len(mailles)), np.nan, dtype=np.float32)
        t[rang_jour, rang_maille] = df[src].to_numpy(np.float32)
        ok = ~np.isnan(t)
        total = ok.astype(float) @ p.T
        with np.errstate(invalid="ignore", divide="ignore"):
            moy = np.where(total > 0, (np.where(ok, t, 0).astype(float) @ p.T) / total, np.nan)
        sortie[nom] = moy.ravel()
    return pd.DataFrame(sortie)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--debut", type=int, default=1990)
    ap.add_argument("--fin", type=int, default=2025)
    args = ap.parse_args()
    configurer_logs()
    racine = Path(args.donnees)
    brut = racine / "brut" / "safran"
    coords = lire_coordonnees(brut / "doc" / "coordonnees_grille_safran_lambert-2-etendu.csv")
    depts, rang_id, poids = poids_departements(racine)
    sortie = racine / "reference" / "calage"
    morceaux = []
    for an in range(args.debut, args.fin + 1):
        morceaux.append(annee(brut / f"QUOT_SIM2_{an}.csv.gz", an, coords, rang_id, poids, depts))
        log.info("%d lue", an)
    r = pd.concat(morceaux, ignore_index=True)
    r.to_parquet(sortie / "eau_departement_quotidien.parquet", index=False)
    log.info("%d lignes, %d départements, valeurs absentes : %s", len(r), r["code_dept"].nunique(),
             r.drop(columns=["code_dept", "date"]).isna().sum().to_dict())


if __name__ == "__main__":
    main()
