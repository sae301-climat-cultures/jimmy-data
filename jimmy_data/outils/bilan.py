"""Bilan de complétude E3 de toutes les séries du stockage, quelle que soit leur source.

Usage :
  python -m jimmy_data.outils.bilan                               toutes les simulations
  python -m jimmy_data.outils.bilan --source NEX_GDDP             une source
  python -m jimmy_data.outils.bilan --periodes 2051-2080 2071-2100   périodes en plus de dim_horizon
  python -m jimmy_data.outils.bilan --paralleles 8                  points répartis sur 8 processus
Sorties :
  - <JIMMY_DATA_DIR>/bilans/<source>/<scenario>/<modele>.parquet  (servi par l'API : GET /bilans)
  - <JIMMY_DATA_DIR>/export/bilan_completude.csv                  (E3, toutes simulations)
Seules les périodes qui recoupent une série sont évaluées. Les valeurs ne sont jamais modifiées.
"""
import argparse
import csv
import logging
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import pandas as pd

from jimmy_data import qualite
from jimmy_data.export import COLONNES_E3, ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.periodes import HORIZONS, lire_libelle
from jimmy_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)


def _bilan_point(stockage: Stockage, sim: Simulation, periodes: list[tuple[int, int]], cal: str,
                 pid: str) -> list[dict]:
    serie = stockage.lire_serie(sim, pid)
    return [qualite.bilan(serie, id_point=pid, source=sim.source, modele=sim.modele, scenario=sim.scenario,
                          annee_debut=a, annee_fin=b, calendrier=cal)
            for a, b in qualite.periodes_couvertes(serie, periodes)]


def bilan_simulation(stockage: Stockage, sim: Simulation, periodes: list[tuple[int, int]],
                     paralleles: int = 1) -> pd.DataFrame:
    cal = stockage.meta(sim).get("calendrier", "standard")
    tache = partial(_bilan_point, stockage, sim, periodes, cal)     # Stockage ne garde que sa racine
    pids = stockage.points_de(sim)
    if paralleles > 1:
        with ProcessPoolExecutor(max_workers=paralleles) as ex:
            par_point = list(ex.map(tache, pids, chunksize=50))
    else:
        par_point = [tache(pid) for pid in pids]
    return pd.DataFrame([l for lignes in par_point for l in lignes], columns=COLONNES_E3)


def resumer(df: pd.DataFrame) -> dict:
    niveaux = df["t_dates"].map(qualite.niveau).value_counts().to_dict() if not df.empty else {}
    return {"lignes": len(df), "incoherences": int(df["n_incoherences"].sum()) if not df.empty else 0, **niveaux}


def points_sans_serie(stockage: Stockage, sim: Simulation, attendus: set[str]) -> list[str]:
    """Points de la référence (E2) sans série : le bilan E3, calculé sur les séries, ne peut pas les voir."""
    return sorted(attendus - set(stockage.points_de(sim)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source")
    ap.add_argument("--modele")
    ap.add_argument("--scenario")
    ap.add_argument("--paralleles", type=int, default=1, help="processus de calcul (un point par tâche)")
    ap.add_argument("--periodes", nargs="*", default=[], help="AAAA-AAAA, en plus des horizons de la base")
    ap.add_argument("--reference", help="point_grille.csv (E2) de la source : signale les points sans série "
                                        "(avec --source ; code de sortie 1 s'il en manque)")
    args = ap.parse_args()
    configurer_logs()
    attendus = set()
    if args.reference:
        if not args.source:
            raise SystemExit("--reference demande --source : chaque source a sa grille.")
        with open(args.reference, encoding="utf-8") as f:
            attendus = {p["id_point"] for p in csv.DictReader(f, delimiter=";")}
    try:
        periodes = list(dict.fromkeys(HORIZONS + [lire_libelle(p) for p in args.periodes]))
    except ValueError as e:
        raise SystemExit(str(e))

    stockage = Stockage()
    sims = [s for s in stockage.simulations()
            if (args.source in (None, s.source)) and (args.modele in (None, s.modele))
            and (args.scenario in (None, s.scenario))]
    if not sims:
        raise SystemExit("Aucune simulation dans le stockage pour ces critères.")
    incomplet = False
    for sim in sims:
        manquants = points_sans_serie(stockage, sim, attendus)
        if manquants:
            incomplet = True
            log.error("%s %s %s : %d points de la référence sans série, dont %s",
                      sim.source, sim.modele, sim.scenario, len(manquants), ", ".join(manquants[:5]))
        df = bilan_simulation(stockage, sim, periodes, args.paralleles)
        stockage.ecrire_bilans(sim, df)
        log.info("%s %s %s : %s", sim.source, sim.modele, sim.scenario, resumer(df))

    tous = [stockage.bilans(s) for s in stockage.simulations()]
    tous = [t for t in tous if not t.empty]
    if tous:
        ecrire_csv(DONNEES / "export" / "bilan_completude.csv",
                   pd.concat(tous).to_dict(orient="records"), COLONNES_E3)
        log.info("E3 écrit : %s", DONNEES / "export" / "bilan_completude.csv")
    if incomplet:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
