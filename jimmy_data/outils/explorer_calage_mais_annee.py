"""Calage du maïs, étape 1 : contrôle de l'année (« mauvaise année pour tous » contre effet propre de la chaleur).

Ce n'est PAS le référentiel. Reprend calage_mais_variables.parquet (explorer_calage_mais) et refait la comparaison
des jeux de variables après avoir retiré la moyenne de l'année (de tous les départements) aux variables et au
rendement.
Usage : python -m jimmy_data.outils.explorer_calage_mais_annee [--lib CHEMIN_SKLEARN]
Sorties, dans reference/calage/ : calage_mais_annee_modeles.csv, calage_mais_annee_comparaisons.csv,
calage_mais_annee_national.csv, calage_mais_annee_seuils.csv.
Cible relative : « perte relative » = anomalie du département inférieure de 10 points ou plus à l'anomalie moyenne
de tous les départements cette année-là.
Deux mesures : AUC calculée année par année puis moyennée (entre départements d'une même année), et AUC groupée.
Validation : année laissée de côté, ou bloc géographique de départements laissé de côté.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)
PERTE_REL = -10.0


def centrer(table: pd.DataFrame, colonnes: list[str]) -> pd.DataFrame:
    """Retire à chaque colonne sa moyenne de l'année (tous départements confondus)."""
    t = table.copy()
    t[colonnes] = t[colonnes] - t.groupby("annee")[colonnes].transform("mean")
    return t


def auc_par_annee(table: pd.DataFrame, y: str, p: np.ndarray) -> pd.Series:
    from sklearn.metrics import roc_auc_score
    sortie = {}
    for a, g in table.assign(_p=p).groupby("annee"):
        if g[y].nunique() == 2:
            sortie[a] = roc_auc_score(g[y], g["_p"])
    return pd.Series(sortie)


def stratifie_mh(t: pd.DataFrame, col: str, c: int, y: str) -> tuple[float, int, int]:
    """Rapport des chances de Mantel-Haenszel : jours chauds ≥ c contre < c, à année égale."""
    num = den = 0.0
    n_avec = n_pairs = 0
    for _, g in t.groupby("annee"):
        h = g[col] >= c
        a, b = int((h & (g[y] == 1)).sum()), int((h & (g[y] == 0)).sum())
        cc, d = int((~h & (g[y] == 1)).sum()), int((~h & (g[y] == 0)).sum())
        n = a + b + cc + d
        if n and a + b and cc + d:
            num += a * d / n
            den += b * cc / n
            n_pairs += 1
        n_avec += a + b
    return (num / den if den else np.nan), n_avec, n_pairs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--lib", default="")
    args = ap.parse_args()
    if args.lib:
        sys.path.insert(0, args.lib)
    configurer_logs()
    from jimmy_data.outils.explorer_calage_mais import JEUX, auc, blocs_geographiques, prevoir
    from scipy.stats import spearmanr

    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    brut = pd.read_parquet(sortie / "calage_mais_variables.parquet")
    variables = [c for c in brut.columns if c not in ("code_dept", "annee", "anomalie", "perte")]
    brut["anomalie_rel"] = brut["anomalie"] - brut.groupby("annee")["anomalie"].transform("mean")
    brut["perte_rel"] = (brut["anomalie_rel"] <= PERTE_REL).astype(int)
    table = centrer(brut, variables)
    log.info("%d lignes ; perte absolue %.1f %%, perte relative %.1f %%", len(table), 100 * brut["perte"].mean(),
             100 * brut["perte_rel"].mean())
    blocs = pd.Series(blocs_geographiques(racine, sorted(table["code_dept"].unique())))
    groupes = {"annee": table["annee"], "bloc": table["code_dept"].map(blocs)}

    resultats, preds = [], {}
    for jeu, f in JEUX.items():
        cols = f(table)
        for nom in ["logit_l2", "foret"]:
            for version, t, cible in [("brut", brut, "perte"), ("centre", table, "perte_rel")]:
                for cle, g in groupes.items():
                    tt = t.assign(perte=t[cible]) if cible != "perte" else t
                    p = prevoir(tt, cols, nom, g)
                    preds[(jeu, nom, version, cle)] = p
                    par_an = auc_par_annee(brut, cible, p)
                    resultats.append({"jeu": jeu, "modele": nom, "version": version, "validation": cle,
                                      "cible": cible, "auc_groupe": round(auc(brut[cible].to_numpy(), p), 3),
                                      "auc_moy_par_annee": round(float(par_an.mean()), 3),
                                      "n_annees": len(par_an)})
            log.info("%s %s fait", jeu, nom)
    pd.DataFrame(resultats).to_csv(sortie / "calage_mais_annee_modeles.csv", sep=";", index=False)

    # Différences d'AUC moyenne par année, intervalle par rééchantillonnage des années
    rng = np.random.default_rng(0)
    comps = []
    for a, b, nom, version in [("stades_chaud32", "cumul_cycle", "logit_l2", "centre"),
                               ("stades_chaud32", "cumul_cycle", "foret", "centre"),
                               ("stades_dose32", "stades_chaud32", "logit_l2", "centre"),
                               ("stades_multi_seuils", "stades_chaud32", "logit_l2", "centre"),
                               ("stades_chaleur_seule", "stades_pluie_seule", "logit_l2", "centre"),
                               ("stades_chaud32", "cumul_cycle", "logit_l2", "brut")]:
        cible = "perte" if version == "brut" else "perte_rel"
        for cle in ["annee", "bloc"]:
            sa = auc_par_annee(brut, cible, preds[(a, nom, version, cle)])
            sb = auc_par_annee(brut, cible, preds[(b, nom, version, cle)])
            d = (sa - sb).dropna().to_numpy()
            boot = [rng.choice(d, len(d)).mean() for _ in range(2000)]
            comps.append({"jeu_a": a, "jeu_b": b, "modele": nom, "version": version, "validation": cle,
                          "diff_auc_par_annee": round(float(d.mean()), 3),
                          "ic95_bas": round(float(np.quantile(boot, 0.025)), 3),
                          "ic95_haut": round(float(np.quantile(boot, 0.975)), 3), "n_annees": len(d)})
    pd.DataFrame(comps).to_csv(sortie / "calage_mais_annee_comparaisons.csv", sep=";", index=False)

    # Niveau national : 36 points
    nat = brut.groupby("annee").mean(numeric_only=True)
    lignes = []
    for v in ["chaud32_FLO", "chaud32_REM", "chaud32_CYC", "dose32_CYC", "P_FLO", "P_REM", "P_CYC", "gel0_VEG"]:
        r, pv = spearmanr(nat[v], nat["anomalie"])
        lignes.append({"variable": v, "spearman_annee_nationale": round(float(r), 3), "p": round(float(pv), 4),
                       "n_annees": len(nat)})
    pd.DataFrame(lignes).to_csv(sortie / "calage_mais_annee_national.csv", sep=";", index=False)

    # Jours tolérés à année égale (Mantel-Haenszel) ; cible = perte relative
    lignes = []
    for col in ["chaud30_FLO", "chaud32_FLO", "chaud34_FLO", "chaud30_REM", "chaud32_REM", "chaud34_REM"]:
        for periode, masque in [("1990-2025", brut["annee"] >= 1990), ("1990-2004", brut["annee"] <= 2004),
                                ("2005-2025", brut["annee"] >= 2005)]:
            t = brut[masque]
            for c in [1, 2, 3, 5, 8]:
                orm, n_avec, n_ann = stratifie_mh(t, col, c, "perte_rel")
                ora, _, _ = stratifie_mh(t, col, c, "perte")
                if n_avec < 15:
                    continue
                lignes.append({"variable": col, "periode": periode, "jours_au_moins": c, "n_avec": n_avec,
                               "n_annees_utiles": n_ann, "or_mh_perte_relative": round(orm, 2),
                               "or_mh_perte_absolue": round(ora, 2)})
    pd.DataFrame(lignes).to_csv(sortie / "calage_mais_annee_seuils.csv", sep=";", index=False)
    log.info("sorties dans %s", sortie)


if __name__ == "__main__":
    main()
