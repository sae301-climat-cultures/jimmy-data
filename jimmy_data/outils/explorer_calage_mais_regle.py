"""Calage du maïs, étape 3 : forme de la règle (jours tolérés, indice continu, hybride) comparée sur les rendements.

Ce n'est PAS le référentiel. Usage (après explorer_calage_mais_eau) :
  python -m jimmy_data.outils.explorer_calage_mais_regle [--lib CHEMIN_SKLEARN]
Une règle = une variable par stade et par famille (chaleur : jours ≥ 32 °C ; eau : jours de SWI < 0,2, ou niveau de
SWI moyen). Quatre façons d'en tirer un score, toutes calibrées sur les années d'entraînement seulement :
  - tolerance : nombre de règles dépassées, chaque règle a un nombre de jours tolérés calé sur les rendements
    (critère : écart « vrais positifs − faux positifs » moyen par année) ;
  - indice : moyenne d'indices continus 0-1, un par règle (sigmoïde ajustée sur les rendements, forme de Le Roux) ;
  - hybride : « tolerance » pour le verdict, « indice » pour départager (verdict puis indice) ;
  - regression : régression logistique sur les variables centrées sur l'année (référence, comme §7 et §8).
Cible : perte relative (10 points sous la moyenne des départements de l'année), AUC moyenne par année, validation
par année laissée de côté ou bloc de départements laissé de côté.
Sorties, dans reference/calage/ : calage_mais_regle_modeles.csv, _comparaisons.csv, _tolerances.csv, _verdict.csv.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.explorer_calage_mais_annee import auc_par_annee, centrer, stratifie_mh
from jimmy_data.outils.explorer_calage_mais_eau import echantillons

log = logging.getLogger(__name__)
GRILLE_JOURS = [0, 1, 2, 3, 5, 8, 12, 20]
QUANTILES = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95]

VARIABLES = {
    "chaleur": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM"],
    "eau_jours": ["tressec_VEG", "tressec_FLO", "tressec_REM"],
    "eau_niveau": ["neg_swi_moy_VEG", "neg_swi_moy_FLO", "neg_swi_moy_REM"],
}
JEUX = {
    "chaleur": VARIABLES["chaleur"],
    "eau_jours": VARIABLES["eau_jours"],
    "eau_niveau": VARIABLES["eau_niveau"],
    "chaleur+eau_jours": VARIABLES["chaleur"] + VARIABLES["eau_jours"],
    "chaleur+eau_niveau": VARIABLES["chaleur"] + VARIABLES["eau_niveau"],
}
METHODES = ["tolerance", "indice", "hybride", "regression"]
COMPARAISONS = [("hybride", "tolerance"), ("hybride", "indice"), ("indice", "tolerance"), ("hybride", "regression"),
                ("tolerance", "regression"), ("indice", "regression")]


def candidats(x: np.ndarray, col: str) -> list[float]:
    if col.startswith("neg_"):
        return sorted(set(np.quantile(x, QUANTILES)))
    return [float(c) for c in GRILLE_JOURS]


def calibrer_seuil(x: np.ndarray, y: np.ndarray, annee: np.ndarray, col: str) -> float:
    """Seuil qui maximise (vrais positifs − faux positifs) moyen par année ; dépassement = x > seuil."""
    annees = np.unique(annee)
    meilleur, score = None, -np.inf
    for t in candidats(x, col):
        ind = x > t
        j = []
        for a in annees:
            m = annee == a
            p, n = y[m].sum(), (1 - y[m]).sum()
            if p and n:
                j.append((ind[m] & (y[m] == 1)).sum() / p - (ind[m] & (y[m] == 0)).sum() / n)
        s = float(np.mean(j)) if j else -np.inf
        if s > score:
            meilleur, score = t, s
    return float(meilleur)


def indices(brut: pd.DataFrame, cols: list[str], entrainement: np.ndarray, test: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Pour un pli : (nombre de règles dépassées, indice moyen, seuils) sur les observations de test."""
    from sklearn.linear_model import LogisticRegression
    y = brut["perte_rel"].to_numpy()
    annee = brut["annee"].to_numpy()
    compte = np.zeros(int(test.sum()))
    indice = np.zeros(int(test.sum()))
    seuils = {}
    for c in cols:
        x = brut[c].fillna(0).to_numpy()
        t = calibrer_seuil(x[entrainement], y[entrainement], annee[entrainement], c)
        seuils[c] = t
        compte += x[test] > t
        s = x[entrainement].std() or 1.0
        m = LogisticRegression(C=100.0, max_iter=1000).fit(((x[entrainement] - x[entrainement].mean()) / s).reshape(-1, 1),
                                                           y[entrainement])
        indice += m.predict_proba(((x[test] - x[entrainement].mean()) / s).reshape(-1, 1))[:, 1]
    return compte, indice / len(cols), seuils


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--lib", default="")
    args = ap.parse_args()
    if args.lib:
        sys.path.insert(0, args.lib)
    configurer_logs()
    from jimmy_data.outils.explorer_calage_mais import blocs_geographiques, prevoir

    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    base = pd.read_parquet(sortie / "calage_mais_eau_variables.parquet")
    echs = echantillons(racine, base)
    modeles, comps, tolerances, verdicts = [], [], [], []
    rng = np.random.default_rng(0)
    for ech in ["long", "non_irrigue"]:
        brut = echs[ech].reset_index(drop=True)
        for c in ["swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM"]:
            brut[f"neg_{c}"] = -brut[c]
        variables = [c for c in brut.columns if c not in ("code_dept", "annee")]
        centre = centrer(brut, variables)
        blocs = pd.Series(blocs_geographiques(racine, sorted(brut["code_dept"].unique())))
        groupes = {"annee": brut["annee"], "bloc": brut["code_dept"].map(blocs)}
        y = brut["perte_rel"].to_numpy()
        for jeu, cols in JEUX.items():
            preds = {}
            for cle, g in groupes.items():
                compte = np.full(len(brut), np.nan)
                indice = np.full(len(brut), np.nan)
                for val in sorted(g.unique()):
                    test = (g == val).to_numpy()
                    ct, ix, seuils = indices(brut, cols, ~test, test)
                    compte[test], indice[test] = ct, ix
                    for c, t in seuils.items():
                        tolerances.append({"echantillon": ech, "jeu": jeu, "validation": cle, "pli": val,
                                           "variable": c, "seuil": t})
                preds[("tolerance", cle)] = compte
                preds[("indice", cle)] = indice
                preds[("hybride", cle)] = compte + indice          # l'indice est < 1 : verdict d'abord, indice ensuite
                preds[("regression", cle)] = prevoir(centre.assign(perte=brut["perte_rel"]), cols, "logit_l2", g)
                for meth in METHODES:
                    par_an = auc_par_annee(brut, "perte_rel", preds[(meth, cle)])
                    modeles.append({"echantillon": ech, "jeu": jeu, "methode": meth, "validation": cle,
                                    "auc_moy_par_annee": round(float(par_an.mean()), 3), "n_annees": len(par_an)})
            for a, b in COMPARAISONS:
                for cle in ["annee", "bloc"]:
                    d = (auc_par_annee(brut, "perte_rel", preds[(a, cle)])
                         - auc_par_annee(brut, "perte_rel", preds[(b, cle)])).dropna().to_numpy()
                    boot = [rng.choice(d, len(d)).mean() for _ in range(2000)]
                    comps.append({"echantillon": ech, "jeu": jeu, "methode_a": a, "methode_b": b, "validation": cle,
                                  "diff_auc_par_annee": round(float(d.mean()), 3),
                                  "ic95_bas": round(float(np.quantile(boot, 0.025)), 3),
                                  "ic95_haut": round(float(np.quantile(boot, 0.975)), 3), "n_annees": len(d)})
            # Verdict « à risque » = au moins k règles dépassées (validation année laissée de côté)
            compte = preds[("tolerance", "annee")]
            for k in [1, 2]:
                flag = compte >= k
                if flag.sum() < 10 or (~flag).sum() < 10:
                    continue
                orm, _, n_ann = stratifie_mh(brut.assign(c=compte), "c", k, "perte_rel")
                verdicts.append({"echantillon": ech, "jeu": jeu, "regles_depassees_au_moins": k,
                                 "part_signalee": round(float(flag.mean()), 3),
                                 "perte_rel_si_signale": round(float(y[flag].mean()), 3),
                                 "perte_rel_sinon": round(float(y[~flag].mean()), 3),
                                 "sensibilite": round(float(flag[y == 1].mean()), 3),
                                 "specificite": round(float((~flag)[y == 0].mean()), 3),
                                 "or_mh_a_annee_egale": round(orm, 2), "n_annees_utiles": n_ann})
            log.info("%s %s fait", ech, jeu)
    pd.DataFrame(modeles).to_csv(sortie / "calage_mais_regle_modeles.csv", sep=";", index=False)
    pd.DataFrame(comps).to_csv(sortie / "calage_mais_regle_comparaisons.csv", sep=";", index=False)
    pd.DataFrame(tolerances).to_csv(sortie / "calage_mais_regle_tolerances.csv", sep=";", index=False)
    pd.DataFrame(verdicts).to_csv(sortie / "calage_mais_regle_verdict.csv", sep=";", index=False)
    log.info("sorties dans %s", sortie)


if __name__ == "__main__":
    main()
