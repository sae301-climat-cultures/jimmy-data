"""Plan 2.5 · Compare les sources sur la période de référence, au même endroit (les communes).

Usage :
  python -m jimmy_data.outils.comparer_sources                       1991-2020, référence DRIAS
  python -m jimmy_data.outils.comparer_sources --periode 1991-2010 --reference NEX_GDDP
Méthode : pour chaque commune rattachée (reference/<SOURCE>/commune_point.csv), on prend la série
du point de la commune dans chaque simulation, on fait la moyenne sur la période, puis la moyenne
sur les communes (chaque commune compte une fois, quelle que soit la taille des mailles).
Une seule trajectoire par modèle : sur 1991-2020, les scénarios ne diffèrent qu'après 2005 (CMIP5)
ou 2014 (CMIP6) ; on prend le premier scénario disponible (SSP245, RCP45) pour ne pas compter
deux fois le même modèle.
Sortie : <JIMMY_DATA_DIR>/export/comparaison_sources_<periode>.csv, et un tableau à l'écran.
Les valeurs ne sont jamais modifiées : c'est un constat, transmis à DATA.
"""
from __future__ import annotations

import argparse
import logging

import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.periodes import lire_libelle
from jimmy_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)
SCENARIOS_PREFERES = ["SSP245", "RCP45", "HIGHRESMIP", "SSP585", "RCP85"]


def une_par_modele(sims: list[Simulation]) -> list[Simulation]:
    """Garde une simulation par (source, modèle), dans l'ordre de SCENARIOS_PREFERES."""
    rang = {s: i for i, s in enumerate(SCENARIOS_PREFERES)}
    choisies: dict[tuple[str, str], Simulation] = {}
    for s in sorted(sims, key=lambda s: rang.get(s.scenario, len(rang))):
        choisies.setdefault((s.source, s.modele), s)
    return sorted(choisies.values())


def moyennes(stockage: Stockage, sim: Simulation, communes: pd.DataFrame, debut: int, fin: int) -> dict | None:
    """Moyennes de la simulation sur la période, d'abord par point puis par commune."""
    par_point = {}
    for pid in communes["id_point"].unique():
        try:
            d = stockage.lire_serie(sim, pid, f"{debut}-01-01", f"{fin}-12-31")
        except FileNotFoundError:
            continue
        if len(d) < 0.9 * 365.25 * (fin - debut + 1):            # période mal couverte : on ne compare pas
            continue
        par_point[pid] = {"t_min": d["t_min"].mean(), "t_max": d["t_max"].mean(), "t_moy": d["t_moy"].mean(),
                          "precip_an": d["precip"].mean() * 365.25}
    if not par_point:
        return None
    lignes = communes[communes["id_point"].isin(par_point)]
    df = pd.DataFrame([par_point[p] for p in lignes["id_point"]])
    return {"source": sim.source, "modele": sim.modele, "scenario": sim.scenario,
            "n_communes": len(lignes), **df.astype("float64").mean().round(2).to_dict()}


def comparer(stockage: Stockage, debut: int, fin: int, reference: str) -> pd.DataFrame:
    lignes = []
    for sim in une_par_modele(stockage.simulations()):
        chemin = DONNEES / "reference" / sim.source / "commune_point.csv"
        if not chemin.exists():
            log.warning("%s : pas de rattachement des communes (rattacher_communes), ignoré", sim.source)
            continue
        communes = pd.read_csv(chemin, sep=";", dtype={"code_insee": str})
        m = moyennes(stockage, sim, communes, debut, fin)
        if m:
            lignes.append(m)
        else:
            log.warning("%s %s %s : période %d-%d non couverte", sim.source, sim.modele, sim.scenario, debut, fin)
    df = pd.DataFrame(lignes)
    if df.empty:
        return df
    ref = df[df["source"] == reference]
    if ref.empty:
        raise ValueError(f"Aucune simulation de la source de référence {reference} sur la période")
    for v in ("t_min", "t_max", "t_moy", "precip_an"):
        df[f"ecart_{v}"] = (df[v] - ref[v].mean()).round(2)
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--periode", default="1991-2020")
    ap.add_argument("--reference", default="DRIAS", help="source dont la moyenne sert de zéro")
    args = ap.parse_args()
    configurer_logs()
    debut, fin = lire_libelle(args.periode)
    df = comparer(Stockage(), debut, fin, args.reference)
    if df.empty:
        raise SystemExit("Aucune simulation ne couvre la période.")
    sortie = DONNEES / "export" / f"comparaison_sources_{debut}_{fin}.csv"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(sortie, sep=";", index=False)
    pd.set_option("display.width", 200)
    print(df.to_string(index=False))
    resume = df.groupby("source")[["ecart_t_min", "ecart_t_max", "ecart_t_moy", "ecart_precip_an"]].mean().round(2)
    print(f"\nÉcart moyen par source à {args.reference} ({debut}-{fin}) :\n{resume.to_string()}")
    log.info("Écrit : %s", sortie)


if __name__ == "__main__":
    main()
