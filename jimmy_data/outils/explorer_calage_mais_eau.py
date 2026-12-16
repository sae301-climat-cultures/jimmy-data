"""Calage du maïs, étape 2 : l'eau (humidité du sol, ETP, drainage, ruissellement) par stade, contre la chaleur.

Ce n'est PAS le référentiel. Usage (après preparer_calage et preparer_calage_eau) :
  python -m jimmy_data.outils.explorer_calage_mais_eau [--lib CHEMIN_SKLEARN]
Deux échantillons :
  - « long » : rendements 1990-2025 (Schauberger puis Agreste), tendance quadratique par département ;
  - « non_irrigue » et « irrigue » : maïs grain Agreste 2010-2025 par mode de conduite, tendance linéaire (16 ans).
    L'eau doit peser plus sur le non irrigué que sur l'irrigué : c'est le test de contrôle.
Pour chaque échantillon, deux versions : brute (perte ≥ 10 % sous la tendance) et centrée sur l'année (variables et
rendement moins la moyenne de l'année, « perte relative » = 10 points sous la moyenne des départements), comme à
l'étape 1. Mesure : AUC hors échantillon, groupée et moyenne par année ; validation par année ou par bloc de
départements laissé de côté.
Sorties, dans reference/calage/ : calage_mais_eau_variables.parquet, calage_mais_eau_modeles.csv,
calage_mais_eau_comparaisons.csv, calage_mais_eau_coefficients.csv, calage_mais_eau_seuils.csv,
calage_mais_eau_national.csv.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.explorer_calage_mais_annee import PERTE_REL, auc_par_annee, centrer, stratifie_mh
from jimmy_data.outils.explorer_jours_toleres import degres_jours

log = logging.getLogger(__name__)
STADES = ["SOL", "VEG", "FLO", "REM", "CYC"]
SEC, TRES_SEC, SATURE = 0.4, 0.2, 0.9          # seuils d'humidité du sol (SWI)

JEUX = {
    "chaleur": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM"],
    "pluie": ["P_SOL", "P_VEG", "P_FLO", "P_REM"],
    "eau_simple": ["swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM", "sec_FLO", "sec_REM"],
    "secheresse": [f"{v}_{s}" for v in ["swi_moy", "swi_min", "sec", "tressec"] for s in ["VEG", "FLO", "REM"]],
    "exces": [f"{v}_{s}" for v in ["drain", "ruis", "sature"] for s in ["VEG", "FLO", "REM"]],
    "bilan": [f"{v}_{s}" for v in ["bilan", "etp"] for s in ["VEG", "FLO", "REM"]],
    "eau_complete": [f"{v}_{s}" for v in ["swi_moy", "swi_min", "sec", "bilan", "drain", "ruis"]
                     for s in ["VEG", "FLO", "REM"]],
    "chaleur_pluie": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "P_SOL", "P_VEG", "P_FLO", "P_REM"],
    "chaleur_eau_simple": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "swi_moy_VEG", "swi_moy_FLO", "swi_moy_REM",
                           "sec_FLO", "sec_REM"],
    "chaleur_eau_complete": ["chaud32_VEG", "chaud32_FLO", "chaud32_REM"] + [
        f"{v}_{s}" for v in ["swi_moy", "swi_min", "sec", "bilan", "drain", "ruis"] for s in ["VEG", "FLO", "REM"]],
    "cycle_chaleur_eau": ["chaud32_CYC", "swi_moy_CYC", "sec_CYC"],
}
COMPARAISONS = [("eau_simple", "pluie"), ("eau_simple", "chaleur"), ("chaleur_eau_simple", "chaleur"),
                ("chaleur_eau_simple", "eau_simple"), ("chaleur_eau_simple", "chaleur_pluie"),
                ("secheresse", "exces"), ("eau_complete", "eau_simple"), ("chaleur_eau_simple", "cycle_chaleur_eau")]


def variables_eau(cube: dict[str, np.ndarray], i0: int, i1: int, cal: dict) -> dict[str, np.ndarray]:
    """Indicateurs d'eau par département et par stade, mêmes fenêtres que explorer_calage_mais.variables_annee."""
    from jimmy_data.outils.explorer_calage_mais import FENETRES
    c = {v: t[i0:i1] for v, t in cube.items()}
    cumul = np.cumsum(degres_jours(c, cal["formule"], cal["base"], cal["plafond"]), axis=0)
    jours = len(cumul)
    debut = {"semis": np.zeros(cumul.shape[1], int)}
    for nom, seuil in cal["bornes"].items():
        debut[nom] = (cumul < seuil).sum(axis=0)
    rang = np.arange(jours)[:, None]
    fen = dict(FENETRES)
    fen["CYC"] = ("levee", "maturite")
    sortie = {}
    swi, etp, pluie = c["swi"], np.nan_to_num(c["etp"]), np.nan_to_num(c["precip"])
    for w, (de, a) in fen.items():
        dans = (rang >= debut[de]) & (rang < np.minimum(debut[a], jours))
        n = np.maximum(dans.sum(axis=0), 1)
        sortie[f"swi_moy_{w}"] = np.where(dans, swi, 0).sum(axis=0) / n
        sortie[f"swi_min_{w}"] = np.where(dans, swi, np.inf).min(axis=0)
        sortie[f"sec_{w}"] = (dans & (swi < SEC)).sum(axis=0).astype(float)
        sortie[f"tressec_{w}"] = (dans & (swi < TRES_SEC)).sum(axis=0).astype(float)
        sortie[f"sature_{w}"] = (dans & (swi > SATURE)).sum(axis=0).astype(float)
        sortie[f"etp_{w}"] = np.where(dans, etp, 0).sum(axis=0)
        sortie[f"bilan_{w}"] = np.where(dans, pluie - etp, 0).sum(axis=0)
        sortie[f"drain_{w}"] = np.where(dans, np.nan_to_num(c["drainage"]), 0).sum(axis=0)
        sortie[f"ruis_{w}"] = np.where(dans, np.nan_to_num(c["ruissellement"]), 0).sum(axis=0)
    for k, v in sortie.items():
        v[~np.isfinite(v)] = np.nan
    return sortie


def anomalies_lineaires(rend: pd.DataFrame, surface_min: float, annees_min: int = 12) -> pd.DataFrame:
    sorties = []
    for dept, g in rend.groupby("code_dept"):
        g = g.dropna(subset=["rendement_q_ha"])
        if g["annee"].nunique() < annees_min or g["surface_ha"].median() < surface_min:
            continue
        x = g["annee"] - g["annee"].mean()
        tendance = np.polyval(np.polyfit(x, g["rendement_q_ha"], 1), x)
        sorties.append(pd.DataFrame({"code_dept": dept, "annee": g["annee"],
                                     "anomalie": 100 * (g["rendement_q_ha"] - tendance) / tendance}))
    return pd.concat(sorties, ignore_index=True)


def construire_base(racine: Path) -> pd.DataFrame:
    from jimmy_data.outils.explorer_calage_mais import CAL, grille, variables_annee
    dossier = racine / "reference" / "calage"
    climat = pd.read_parquet(dossier / "climat_departement_quotidien.parquet")
    dates, depts, cube = grille(climat)
    eau = pd.read_parquet(dossier / "eau_departement_quotidien.parquet")
    for nom, col in [("etp", "etp"), ("swi", "swi"), ("drainage", "drainage"), ("ruissellement", "ruissellement")]:
        cube[nom] = eau.pivot(index="date", columns="code_dept", values=col).reindex(index=dates,
                                                                                     columns=depts).to_numpy()
    lignes = []
    for annee in range(1990, 2026):
        i0 = dates.get_loc(pd.Timestamp(annee, *CAL["semis"]))
        i1 = dates.get_loc(pd.Timestamp(annee, 10, 31)) + 1
        v = variables_annee(cube, i0, i1)
        v.update(variables_eau(cube, i0, i1, CAL))
        lignes.append(pd.DataFrame({"code_dept": depts, "annee": annee, **v}))
    return pd.concat(lignes, ignore_index=True)


def echantillons(racine: Path, base: pd.DataFrame) -> dict[str, pd.DataFrame]:
    dossier = racine / "reference"
    brut = pd.read_parquet(dossier / "calage" / "calage_mais_variables.parquet")[["code_dept", "annee", "anomalie"]]
    sortie = {"long": brut.merge(base, on=["code_dept", "annee"])}
    r = pd.read_csv(dossier / "rendements" / "rendements_departement.csv", sep=";", dtype={"code_dept": str})
    for nom, culture in [("non_irrigue", "MAIS_GRAIN_NON_IRRIGUE"), ("irrigue", "MAIS_GRAIN_IRRIGUE")]:
        rr = r[(r["culture"] == culture) & r["annee"].between(2010, 2025)]
        ano = anomalies_lineaires(rr, surface_min=1000)
        sortie[nom] = ano.merge(base, on=["code_dept", "annee"])
    for t in sortie.values():
        t["perte"] = (t["anomalie"] <= -10.0).astype(int)
        t["anomalie_rel"] = t["anomalie"] - t.groupby("annee")["anomalie"].transform("mean")
        t["perte_rel"] = (t["anomalie_rel"] <= PERTE_REL).astype(int)
    return sortie


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--lib", default="")
    args = ap.parse_args()
    if args.lib:
        sys.path.insert(0, args.lib)
    configurer_logs()
    from jimmy_data.outils.explorer_calage_mais import auc, blocs_geographiques, modele, prevoir
    from scipy.stats import spearmanr

    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    base = construire_base(racine)
    base.to_parquet(sortie / "calage_mais_eau_variables.parquet", index=False)
    echs = echantillons(racine, base)
    variables = [c for c in base.columns if c not in ("code_dept", "annee")]
    rng = np.random.default_rng(0)
    modeles, comps, coefs, nationaux, seuils = [], [], [], [], []
    for ech, brut in echs.items():
        brut = brut.reset_index(drop=True)
        log.info("%s : %d lignes, %d départements, %d années, perte %.1f %%, perte relative %.1f %%", ech, len(brut),
                 brut["code_dept"].nunique(), brut["annee"].nunique(), 100 * brut["perte"].mean(),
                 100 * brut["perte_rel"].mean())
        centre = centrer(brut, variables)
        blocs = pd.Series(blocs_geographiques(racine, sorted(brut["code_dept"].unique())))
        groupes = {"annee": brut["annee"], "bloc": brut["code_dept"].map(blocs)}
        preds = {}
        for jeu, cols in JEUX.items():
            for nom in ["logit_l2", "foret"]:
                for version, t, cible in [("brut", brut, "perte"), ("centre", centre, "perte_rel")]:
                    for cle, g in groupes.items():
                        tt = t.assign(perte=brut[cible])
                        p = prevoir(tt, cols, nom, g)
                        preds[(jeu, nom, version, cle)] = p
                        par_an = auc_par_annee(brut, cible, p)
                        modeles.append({"echantillon": ech, "jeu": jeu, "modele": nom, "version": version,
                                        "validation": cle, "auc_groupe": round(auc(brut[cible].to_numpy(), p), 3),
                                        "auc_moy_par_annee": round(float(par_an.mean()), 3),
                                        "n_annees": len(par_an)})
            log.info("%s %s fait", ech, jeu)
        for a, b in COMPARAISONS:
            for nom in ["logit_l2", "foret"]:
                for version in ["centre", "brut"]:
                    cible = "perte" if version == "brut" else "perte_rel"
                    for cle in ["annee", "bloc"]:
                        sa = auc_par_annee(brut, cible, preds[(a, nom, version, cle)])
                        sb = auc_par_annee(brut, cible, preds[(b, nom, version, cle)])
                        d = (sa - sb).dropna().to_numpy()
                        if len(d) < 5:
                            continue
                        boot = [rng.choice(d, len(d)).mean() for _ in range(2000)]
                        comps.append({"echantillon": ech, "jeu_a": a, "jeu_b": b, "modele": nom, "version": version,
                                      "validation": cle, "diff_auc_par_annee": round(float(d.mean()), 3),
                                      "ic95_bas": round(float(np.quantile(boot, 0.025)), 3),
                                      "ic95_haut": round(float(np.quantile(boot, 0.975)), 3), "n_annees": len(d)})
        # Poids relatifs : coefficients standardisés d'une régression logistique sur l'échantillon centré
        for jeu in ["chaleur_eau_simple", "chaleur_pluie"]:
            cols = JEUX[jeu]
            m = modele("logit_l2").fit(centre[cols].fillna(0).to_numpy(), brut["perte_rel"].to_numpy())
            for c, w in zip(cols, m[-1].coef_[0]):
                coefs.append({"echantillon": ech, "jeu": jeu, "variable": c, "coef_standardise": round(float(w), 3)})
        nat = brut.groupby("annee").mean(numeric_only=True)
        for v in ["chaud32_FLO", "chaud32_CYC", "swi_moy_FLO", "swi_moy_REM", "swi_moy_CYC", "sec_FLO", "sec_REM",
                  "bilan_CYC", "drain_CYC", "P_FLO", "P_CYC"]:
            r, pv = spearmanr(nat[v], nat["anomalie"])
            nationaux.append({"echantillon": ech, "variable": v, "spearman_annee_nationale": round(float(r), 3),
                              "p": round(float(pv), 4), "n_annees": len(nat)})
        for col in ["sec_VEG", "sec_FLO", "sec_REM", "tressec_FLO", "tressec_REM", "sature_FLO"]:
            for c in [1, 5, 10, 20, 30]:
                orm, n_avec, n_ann = stratifie_mh(brut, col, c, "perte_rel")
                if n_avec >= 15:
                    seuils.append({"echantillon": ech, "variable": col, "jours_au_moins": c, "n_avec": n_avec,
                                   "n_annees_utiles": n_ann, "or_mh_perte_relative": round(orm, 2),
                                   "taux_perte_relative_avec": round(float(brut.loc[brut[col] >= c, "perte_rel"].mean()), 3),
                                   "taux_perte_relative_sans": round(float(brut.loc[brut[col] < c, "perte_rel"].mean()), 3)})
    pd.DataFrame(modeles).to_csv(sortie / "calage_mais_eau_modeles.csv", sep=";", index=False)
    pd.DataFrame(comps).to_csv(sortie / "calage_mais_eau_comparaisons.csv", sep=";", index=False)
    pd.DataFrame(coefs).to_csv(sortie / "calage_mais_eau_coefficients.csv", sep=";", index=False)
    pd.DataFrame(nationaux).to_csv(sortie / "calage_mais_eau_national.csv", sep=";", index=False)
    pd.DataFrame(seuils).to_csv(sortie / "calage_mais_eau_seuils.csv", sep=";", index=False)
    log.info("sorties dans %s", sortie)


if __name__ == "__main__":
    main()
