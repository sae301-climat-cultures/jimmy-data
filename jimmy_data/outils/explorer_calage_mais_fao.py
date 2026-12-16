"""Calage du maïs, étape 4 : bilan hydrique propre au maïs (FAO-56) contre l'humidité du sol (SWI, SSWI).

Ce n'est PAS le référentiel. Usage (après preparer_calage_eau et explorer_calage_mais_eau) :
  python -m jimmy_data.outils.explorer_calage_mais_fao [--lib CHEMIN_SKLEARN]
Bilan quotidien par département, méthode du coefficient cultural unique de FAO-56 (Allen et al. 1998, ch. 6 et 8) :
  - ETc = Kc × ETP (ETP de SIM2) ; Kc suit les degrés-jours du maïs : initial (jusqu'à la levée), croissance
    linéaire jusqu'au début de floraison, mi-saison 1,20 jusqu'à la fin de floraison, puis décroissance linéaire
    jusqu'à la maturité vers Kc fin (tableau 12 : 1,20 ; 0,60 grain humide, 0,35 grain sec) ;
  - eau totale disponible TAW = réserve utile du sol (mm, moyenne du département) ; p = 0,55 (tableau 22),
    corrigé chaque jour par p = 0,55 + 0,04 (5 − ETc), borné à [0,1 ; 0,8] ;
  - déplétion Dr : Dr(t) = Dr(t−1) − (pluie − ruissellement) + ETa, bornée à [0, TAW] ; Dr(0) = TAW × (1 − SWI du
    jour du semis) ; coefficient de stress Ks = 1 si Dr ≤ p·TAW, sinon (TAW − Dr) / ((1 − p) TAW) ; ETa = Ks × ETc.
Valeurs supposées, non lues dans la source : Kc initial = 0,30 (illisible dans la page consultée), Kc fin = 0,60.
Indicateurs par stade : jours de stress (Ks < 1), déficit relatif 1 − ΣETa/ΣETc, jours de SWI < 0,45 (seuil FAO-56
pour le maïs grain), jours de SSWI < −0,84 et < −1,64 (Vidal et al. 2010).
Même évaluation que explorer_calage_mais_eau (perte relative, AUC moyenne par année, année ou bloc laissé de côté).
Sorties, dans reference/calage/ : calage_mais_fao_variables.parquet, _modeles.csv, _comparaisons.csv, _national.csv,
_seuils.csv.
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
from jimmy_data.outils.explorer_jours_toleres import degres_jours

log = logging.getLogger(__name__)
KC_INI, KC_MID, KC_FIN = 0.30, 1.20, 0.60
P_TABLE = 0.55
SEUIL_SWI = 1 - P_TABLE            # 0,45 : eau restante au seuil de stress (FAO-56)
SSWI_SEC, SSWI_TRES_SEC = -0.84, -1.64

JEUX = {
    "chaleur": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM"],
    "swi_04": ["swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM", "sec_FLO", "sec_REM"],
    "swi_045": ["swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM", "sec45_FLO", "sec45_REM"],
    "sswi": ["ss084_VEG", "ss084_FLO", "ss084_REM", "ss164_FLO", "ss164_REM"],
    "fao_stress": ["stress_VEG", "stress_FLO", "stress_REM"],
    "fao_deficit": ["def_VEG", "def_FLO", "def_REM"],
    "fao": ["stress_VEG", "stress_FLO", "stress_REM", "def_VEG", "def_FLO", "def_REM"],
    "chaleur+swi_045": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM",
                        "sec45_FLO", "sec45_REM"],
    "chaleur+sswi": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "ss084_VEG", "ss084_FLO", "ss084_REM", "ss164_FLO",
                     "ss164_REM"],
    "chaleur+fao": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "stress_VEG", "stress_FLO", "stress_REM", "def_VEG",
                    "def_FLO", "def_REM"],
    "chaleur+fao_deficit": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "def_VEG", "def_FLO", "def_REM"],
}
COMPARAISONS = [("fao", "swi_045"), ("fao_deficit", "swi_045"), ("fao_stress", "swi_045"), ("sswi", "swi_045"),
                ("swi_045", "swi_04"), ("fao", "chaleur"), ("chaleur+fao", "chaleur+swi_045"),
                ("chaleur+fao", "fao"), ("chaleur+fao", "chaleur"), ("chaleur+sswi", "chaleur+swi_045")]


def reserve_utile(racine: Path, depts: list[str]) -> np.ndarray:
    c = pd.read_csv(racine / "reference" / "sol" / "reserve_utile_commune.csv", sep=";", dtype={"code_dept": str})
    ru = c.groupby("code_dept")["ru_mm"].mean().reindex(depts)
    log.info("réserve utile par département : médiane %.0f mm, %d départements sans valeur (remplacés par la médiane)",
             ru.median(), int(ru.isna().sum()))
    return ru.fillna(ru.median()).to_numpy()


def kc_courbe(cumul: np.ndarray, bornes: dict) -> np.ndarray:
    """Kc selon le cumul de degrés-jours du cycle (levée, début et fin de floraison, maturité)."""
    lev, dfl, ffl, mat = bornes["levee"], bornes["debut_floraison"], bornes["fin_floraison"], bornes["maturite"]
    return np.interp(cumul, [0, lev, dfl, ffl, mat], [KC_INI, KC_INI, KC_MID, KC_MID, KC_FIN])


def variables_fao(cube: dict[str, np.ndarray], i0: int, i1: int, cal: dict, taw: np.ndarray) -> dict[str, np.ndarray]:
    from jimmy_data.outils.explorer_calage_mais import FENETRES
    c = {v: t[i0:i1] for v, t in cube.items()}
    cumul = np.cumsum(degres_jours(c, cal["formule"], cal["base"], cal["plafond"]), axis=0)
    jours, nd = cumul.shape
    debut = {"semis": np.zeros(nd, int)}
    for nom, seuil in cal["bornes"].items():
        debut[nom] = (cumul < seuil).sum(axis=0)
    etp = np.nan_to_num(c["etp"])
    pluie_eff = np.maximum(np.nan_to_num(c["precip"]) - np.nan_to_num(c["ruissellement"]), 0)
    kc = kc_courbe(cumul, cal["bornes"])
    etc = kc * etp
    p = np.clip(P_TABLE + 0.04 * (5.0 - etc), 0.1, 0.8)
    dr = taw * (1.0 - np.clip(np.nan_to_num(c["swi"][0]), 0, 1))
    eta = np.zeros_like(etc)
    ks_tab = np.ones_like(etc)
    for t in range(jours):
        raw = p[t] * taw
        ks = np.where(dr <= raw, 1.0, np.clip((taw - dr) / np.maximum((1 - p[t]) * taw, 1e-6), 0, 1))
        ks_tab[t] = ks
        eta[t] = ks * etc[t]
        dr = np.clip(dr - pluie_eff[t] + eta[t], 0, taw)
    rang = np.arange(jours)[:, None]
    fen = dict(FENETRES)
    fen["CYC"] = ("levee", "maturite")
    swi, sswi = np.nan_to_num(c["swi"]), np.nan_to_num(c["sswi"])
    sortie = {}
    for w, (de, a) in fen.items():
        dans = (rang >= debut[de]) & (rang < np.minimum(debut[a], jours))
        sortie[f"stress_{w}"] = (dans & (ks_tab < 1.0)).sum(axis=0).astype(float)
        besoin = np.where(dans, etc, 0).sum(axis=0)
        reel = np.where(dans, eta, 0).sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            sortie[f"def_{w}"] = np.where(besoin > 0, 1 - reel / besoin, 0.0)
        sortie[f"defmm_{w}"] = besoin - reel
        sortie[f"sec45_{w}"] = (dans & (swi < SEUIL_SWI)).sum(axis=0).astype(float)
        sortie[f"ss084_{w}"] = (dans & (sswi < SSWI_SEC)).sum(axis=0).astype(float)
        sortie[f"ss164_{w}"] = (dans & (sswi < SSWI_TRES_SEC)).sum(axis=0).astype(float)
    return sortie


def construire_fao(racine: Path) -> pd.DataFrame:
    from jimmy_data.outils.explorer_calage_mais import CAL, grille
    dossier = racine / "reference" / "calage"
    climat = pd.read_parquet(dossier / "climat_departement_quotidien.parquet")
    dates, depts, cube = grille(climat)
    eau = pd.read_parquet(dossier / "eau_departement_quotidien.parquet")
    for col in ["etp", "swi", "drainage", "ruissellement", "sswi"]:
        cube[col] = eau.pivot(index="date", columns="code_dept", values=col).reindex(index=dates, columns=depts).to_numpy()
    taw = reserve_utile(racine, depts)
    lignes = []
    for annee in range(1990, 2026):
        i0 = dates.get_loc(pd.Timestamp(annee, *CAL["semis"]))
        i1 = dates.get_loc(pd.Timestamp(annee, 10, 31)) + 1
        lignes.append(pd.DataFrame({"code_dept": depts, "annee": annee, **variables_fao(cube, i0, i1, CAL, taw)}))
    return pd.concat(lignes, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--lib", default="")
    args = ap.parse_args()
    if args.lib:
        sys.path.insert(0, args.lib)
    configurer_logs()
    from jimmy_data.outils.explorer_calage_mais import auc, blocs_geographiques, prevoir
    from scipy.stats import spearmanr

    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    base = pd.read_parquet(sortie / "calage_mais_eau_variables.parquet")
    fao = construire_fao(racine)
    fao.to_parquet(sortie / "calage_mais_fao_variables.parquet", index=False)
    base = base.merge(fao, on=["code_dept", "annee"])
    echs = echantillons(racine, base)
    variables = [c for c in base.columns if c not in ("code_dept", "annee")]
    rng = np.random.default_rng(0)
    modeles, comps, nationaux, seuils = [], [], [], []
    for ech, brut in echs.items():
        brut = brut.reset_index(drop=True)
        centre = centrer(brut, variables)
        blocs = pd.Series(blocs_geographiques(racine, sorted(brut["code_dept"].unique())))
        groupes = {"annee": brut["annee"], "bloc": brut["code_dept"].map(blocs)}
        log.info("%s : %d lignes", ech, len(brut))
        preds = {}
        for jeu, cols in JEUX.items():
            for nom in ["logit_l2", "foret"]:
                for cle, g in groupes.items():
                    p = prevoir(centre.assign(perte=brut["perte_rel"]), cols, nom, g)
                    preds[(jeu, nom, cle)] = p
                    par_an = auc_par_annee(brut, "perte_rel", p)
                    modeles.append({"echantillon": ech, "jeu": jeu, "modele": nom, "validation": cle,
                                    "auc_groupe": round(auc(brut["perte_rel"].to_numpy(), p), 3),
                                    "auc_moy_par_annee": round(float(par_an.mean()), 3), "n_annees": len(par_an)})
            log.info("%s %s fait", ech, jeu)
        for a, b in COMPARAISONS:
            for nom in ["logit_l2", "foret"]:
                for cle in ["annee", "bloc"]:
                    d = (auc_par_annee(brut, "perte_rel", preds[(a, nom, cle)])
                         - auc_par_annee(brut, "perte_rel", preds[(b, nom, cle)])).dropna().to_numpy()
                    if len(d) < 5:
                        continue
                    boot = [rng.choice(d, len(d)).mean() for _ in range(2000)]
                    comps.append({"echantillon": ech, "jeu_a": a, "jeu_b": b, "modele": nom, "validation": cle,
                                  "diff_auc_par_annee": round(float(d.mean()), 3),
                                  "ic95_bas": round(float(np.quantile(boot, 0.025)), 3),
                                  "ic95_haut": round(float(np.quantile(boot, 0.975)), 3), "n_annees": len(d)})
        nat = brut.groupby("annee").mean(numeric_only=True)
        for v in ["stress_FLO", "stress_REM", "stress_CYC", "def_FLO", "def_REM", "def_CYC", "defmm_CYC", "sec45_REM",
                  "sec45_FLO", "ss084_REM", "ss164_FLO", "swi_moy_REM", "chaud32_FLO"]:
            r, pv = spearmanr(nat[v], nat["anomalie"])
            nationaux.append({"echantillon": ech, "variable": v, "spearman_annee_nationale": round(float(r), 3),
                              "p": round(float(pv), 4), "n_annees": len(nat)})
        for col in ["stress_FLO", "stress_REM", "sec45_FLO", "sec45_REM", "ss164_FLO", "ss164_REM"]:
            for c in [1, 5, 10, 20]:
                orm, n_avec, n_ann = stratifie_mh(brut, col, c, "perte_rel")
                if n_avec >= 15:
                    seuils.append({"echantillon": ech, "variable": col, "jours_au_moins": c, "n_avec": n_avec,
                                   "n_annees_utiles": n_ann, "or_mh_perte_relative": round(orm, 2),
                                   "perte_relative_avec": round(float(brut.loc[brut[col] >= c, "perte_rel"].mean()), 3),
                                   "perte_relative_sans": round(float(brut.loc[brut[col] < c, "perte_rel"].mean()), 3)})
    pd.DataFrame(modeles).to_csv(sortie / "calage_mais_fao_modeles.csv", sep=";", index=False)
    pd.DataFrame(comps).to_csv(sortie / "calage_mais_fao_comparaisons.csv", sep=";", index=False)
    pd.DataFrame(nationaux).to_csv(sortie / "calage_mais_fao_national.csv", sep=";", index=False)
    pd.DataFrame(seuils).to_csv(sortie / "calage_mais_fao_seuils.csv", sep=";", index=False)
    log.info("sorties dans %s", sortie)


if __name__ == "__main__":
    main()
