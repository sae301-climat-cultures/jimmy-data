"""Exploration du calage sur les rendements : maïs grain, gel, chaleur et pluie par stade (1990-2025).

Ce n'est PAS le référentiel : ce sont des essais pour choisir la forme du score et du seuil par stade.
Usage (après preparer_calage) :
  python -m jimmy_data.outils.explorer_calage_mais [--semis 4 20] [--lib CHEMIN_SKLEARN]
Dépendances : scikit-learn (hors requirements ; passer --lib si installé dans un dossier à part).
Entrées : reference/calage/climat_departement_quotidien.parquet et rendements_MAIS_GRAIN.csv.
Sorties, dans reference/calage/ : calage_mais_variables.parquet (une ligne par département et année),
calage_mais_modeles.csv (pouvoir de prédiction hors échantillon), calage_mais_comparaisons.csv (différences
entre jeux de variables, intervalle par rééchantillonnage des années), calage_mais_seuils.csv (taux de perte
selon le nombre de jours chauds).
Cible : « perte » = rendement d'au moins 10 % sous la tendance du département (polynôme de degré 2 sur
1990-2025, comme Schauberger et al. 2021 avec un lissage LOESS). Les stades viennent de degrés-jours depuis un
semis fixe (CALENDRIERS du maïs) : si le semis réel diffère, les fenêtres sont décalées.
Validation : une année laissée de côté, et un bloc géographique de départements laissé de côté.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.explorer_jours_toleres import CALENDRIERS, degres_jours

log = logging.getLogger(__name__)

CAL = CALENDRIERS["MAIS_GRAIN"]
SEUILS_CHAUD = [30.0, 32.0, 34.0, 36.0]
FENETRES = {"SOL": ("semis", "levee"), "VEG": ("levee", "debut_floraison"),
            "FLO": ("debut_floraison", "fin_floraison"), "REM": ("fin_floraison", "maturite")}
PERTE = -10.0                  # % sous la tendance
SURFACE_MIN, ANNEES_MIN = 3000, 20


def grille(climat: pd.DataFrame) -> tuple[pd.DatetimeIndex, list[str], dict[str, np.ndarray]]:
    dates = pd.DatetimeIndex(sorted(climat["date"].unique()))
    depts = sorted(climat["code_dept"].unique())
    cube = {}
    for v in ["t_min", "t_max", "t_moy", "precip"]:
        cube[v] = climat.pivot(index="date", columns="code_dept", values=v).reindex(index=dates, columns=depts).to_numpy()
    return dates, depts, cube


def variables_annee(cube: dict[str, np.ndarray], i0: int, i1: int) -> dict[str, np.ndarray]:
    """Indicateurs par département pour le cycle commençant à la ligne i0 (semis) et s'arrêtant avant i1."""
    c = {v: t[i0:i1] for v, t in cube.items()}
    cumul = np.cumsum(degres_jours(c, CAL["formule"], CAL["base"], CAL["plafond"]), axis=0)
    jours = len(cumul)
    debut = {"semis": np.zeros(cumul.shape[1], int)}
    for nom, seuil in CAL["bornes"].items():
        debut[nom] = (cumul < seuil).sum(axis=0)           # jours avant d'atteindre le cumul
    mature = debut["maturite"] < jours
    rang = np.arange(jours)[:, None]
    sortie = {"mature": mature.astype(float)}
    fen = dict(FENETRES)
    fen["CYC"] = ("levee", "maturite")
    for w, (de, a) in fen.items():
        dans = (rang >= debut[de]) & (rang < np.minimum(debut[a], jours))
        sortie[f"jours_{w}"] = dans.sum(axis=0).astype(float)
        sortie[f"P_{w}"] = np.where(dans, np.nan_to_num(c["precip"]), 0).sum(axis=0)
        sortie[f"pluvieux_{w}"] = (dans & (np.nan_to_num(c["precip"]) >= 1.0)).sum(axis=0).astype(float)
        for s in SEUILS_CHAUD:
            sortie[f"chaud{int(s)}_{w}"] = (dans & (c["t_max"] >= s)).sum(axis=0).astype(float)
        sortie[f"dose32_{w}"] = np.where(dans, np.maximum(np.nan_to_num(c["t_max"]) - 32.0, 0), 0).sum(axis=0)
        sortie[f"gel0_{w}"] = (dans & (c["t_min"] <= 0.0)).sum(axis=0).astype(float)
        sortie[f"gel2_{w}"] = (dans & (c["t_min"] <= -2.0)).sum(axis=0).astype(float)
    return sortie


def anomalies(rend: pd.DataFrame) -> pd.DataFrame:
    """Écart (%) à la tendance quadratique du département, ajustée SANS l'année évaluée (pas de fuite) ;
    même méthode que explorer_calage_ble (audit du 03/12)."""
    sorties = []
    for dept, g in rend.groupby("code_dept"):
        g = g.dropna(subset=["rendement_q_ha"]).reset_index(drop=True)
        if g["annee"].nunique() < ANNEES_MIN or g["surface_ha"].median() < SURFACE_MIN:
            continue
        x = (g["annee"] - 2007.5).to_numpy()
        y = g["rendement_q_ha"].to_numpy()
        tend = np.array([np.polyval(np.polyfit(np.delete(x, k), np.delete(y, k), 2), x[k]) for k in range(len(g))])
        sorties.append(pd.DataFrame({"code_dept": dept, "annee": g["annee"], "anomalie": 100 * (y - tend) / tend}))
    return pd.concat(sorties, ignore_index=True)


def construire(racine: Path, semis: tuple[int, int]) -> pd.DataFrame:
    climat = pd.read_parquet(racine / "reference" / "calage" / "climat_departement_quotidien.parquet")
    dates, depts, cube = grille(climat)
    rend = pd.read_csv(racine / "reference" / "calage" / "rendements_MAIS_GRAIN.csv", sep=";", dtype={"code_dept": str})
    rend = rend[rend["annee"].between(1990, 2025)]
    ano = anomalies(rend)
    lignes = []
    for annee in range(1990, 2026):
        d0, d1 = pd.Timestamp(annee, *semis), pd.Timestamp(annee, 10, 31)
        v = variables_annee(cube, dates.get_loc(d0), dates.get_loc(d1) + 1)
        lignes.append(pd.DataFrame({"code_dept": depts, "annee": annee, **v}))
    base = pd.concat(lignes, ignore_index=True)
    table = ano.merge(base, on=["code_dept", "annee"])
    table["perte"] = (table["anomalie"] <= PERTE).astype(int)
    return table


def blocs_geographiques(racine: Path, depts: list[str], k: int = 6) -> dict[str, int]:
    from sklearn.cluster import KMeans
    c = pd.read_csv(racine / "reference" / "SAFRAN" / "france" / "commune_point.csv", sep=";", dtype={"code_dept": str})
    centre = c.groupby("code_dept")[["lat_centre", "lon_centre"]].mean().reindex(depts)
    km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(centre.to_numpy())
    return dict(zip(depts, km.labels_))


JEUX = {
    "cumul_cycle": lambda t: ["chaud32_CYC", "P_CYC"],
    "cumul_cycle_dose": lambda t: ["dose32_CYC", "P_CYC"],
    "stades_chaud32": lambda t: ["chaud32_VEG", "chaud32_FLO", "chaud32_REM", "P_SOL", "P_VEG", "P_FLO", "P_REM",
                                 "gel0_SOL", "gel0_VEG"],
    "stades_dose32": lambda t: ["dose32_VEG", "dose32_FLO", "dose32_REM", "P_SOL", "P_VEG", "P_FLO", "P_REM",
                                "gel0_SOL", "gel0_VEG"],
    "stades_multi_seuils": lambda t: [c for c in t.columns if c.startswith(("chaud", "P_", "gel", "pluvieux_"))
                                      and not c.endswith("_CYC")],
    "stades_chaleur_seule": lambda t: ["chaud32_VEG", "chaud32_FLO", "chaud32_REM"],
    "stades_pluie_seule": lambda t: ["P_SOL", "P_VEG", "P_FLO", "P_REM"],
}


def modele(nom: str):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    if nom == "logit_l2":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=2000))
    if nom == "logit_l1":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.1, penalty="l1", solver="liblinear", max_iter=2000))
    return RandomForestClassifier(n_estimators=300, min_samples_leaf=15, n_jobs=-1, random_state=0)


def prevoir(table: pd.DataFrame, colonnes: list[str], nom: str, groupe: pd.Series) -> np.ndarray:
    """Probabilité de perte hors échantillon : chaque observation est prédite par un modèle qui n'a pas vu son groupe."""
    X, y = table[colonnes].fillna(0).to_numpy(), table["perte"].to_numpy()
    p = np.full(len(table), np.nan)
    for g in sorted(groupe.unique()):
        test = (groupe == g).to_numpy()
        m = modele(nom).fit(X[~test], y[~test])
        p[test] = m.predict_proba(X[test])[:, 1]
    return p


def auc(y: np.ndarray, p: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--semis", nargs=2, type=int, default=list(CAL["semis"]))
    ap.add_argument("--lib", default="")
    args = ap.parse_args()
    if args.lib:
        sys.path.insert(0, args.lib)
    configurer_logs()
    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    table = construire(racine, tuple(args.semis))
    table.to_parquet(sortie / "calage_mais_variables.parquet", index=False)
    log.info("%d couples département × année, %d départements, taux de perte %.1f %%", len(table),
             table["code_dept"].nunique(), 100 * table["perte"].mean())
    blocs = pd.Series(blocs_geographiques(racine, sorted(table["code_dept"].unique())))
    groupes = {"annee": table["annee"], "bloc": table["code_dept"].map(blocs)}
    y = table["perte"].to_numpy()
    resultats, predictions = [], {}
    for jeu, f in JEUX.items():
        cols = f(table)
        for nom in ["logit_l2", "logit_l1", "foret"]:
            ligne = {"jeu": jeu, "modele": nom, "n_variables": len(cols)}
            for cle, g in groupes.items():
                p = prevoir(table, cols, nom, g)
                predictions[(jeu, nom, cle)] = p
                ligne[f"auc_{cle}"] = round(auc(y, p), 3)
            resultats.append(ligne)
            log.info("%s", ligne)
    pd.DataFrame(resultats).to_csv(sortie / "calage_mais_modeles.csv", sep=";", index=False)

    # Différences entre jeux de variables, intervalle par rééchantillonnage des années
    rng = np.random.default_rng(0)
    annees = np.array(sorted(table["annee"].unique()))
    comparaisons = []
    for a, b, nom in [("stades_chaud32", "cumul_cycle", "logit_l2"), ("stades_dose32", "stades_chaud32", "logit_l2"),
                      ("stades_multi_seuils", "stades_chaud32", "logit_l2"), ("stades_chaud32", "cumul_cycle", "foret"),
                      ("stades_chaleur_seule", "stades_pluie_seule", "logit_l2")]:
        for cle in ["annee", "bloc"]:
            pa, pb = predictions[(a, nom, cle)], predictions[(b, nom, cle)]
            diffs = []
            for _ in range(300):
                tirage = rng.choice(annees, len(annees))
                idx = np.concatenate([np.where(table["annee"].to_numpy() == t)[0] for t in tirage])
                if len(set(y[idx])) < 2:
                    continue
                diffs.append(auc(y[idx], pa[idx]) - auc(y[idx], pb[idx]))
            comparaisons.append({"jeu_a": a, "jeu_b": b, "modele": nom, "validation": cle,
                                 "diff_auc": round(auc(y, pa) - auc(y, pb), 3),
                                 "ic95_bas": round(float(np.quantile(diffs, 0.025)), 3),
                                 "ic95_haut": round(float(np.quantile(diffs, 0.975)), 3)})
    pd.DataFrame(comparaisons).to_csv(sortie / "calage_mais_comparaisons.csv", sep=";", index=False)

    # Taux de perte selon le nombre de jours chauds, par stade et par période
    lignes = []
    prior = table["perte"].mean()
    for col in ["chaud30_FLO", "chaud32_FLO", "chaud34_FLO", "chaud36_FLO", "chaud30_REM", "chaud32_REM", "chaud34_REM",
                "chaud30_CYC", "chaud32_CYC", "chaud34_CYC"]:
        for periode, masque in [("1990-2025", table["annee"] >= 1990), ("1990-2004", table["annee"] <= 2004),
                                ("2005-2025", table["annee"] >= 2005)]:
            t = table[masque]
            for c in [1, 2, 3, 5, 8, 12]:
                haut = t[t[col] >= c]
                bas = t[t[col] < c]
                if len(haut) < 15 or len(bas) < 15:
                    continue
                ph, pb_ = haut["perte"].mean(), bas["perte"].mean()
                oh = max(ph, 1e-3) / max(1 - ph, 1e-3)
                ob = max(pb_, 1e-3) / max(1 - pb_, 1e-3)
                lignes.append({"variable": col, "periode": periode, "jours_au_moins": c, "n_avec": len(haut),
                               "taux_perte_avec": round(ph, 3), "taux_perte_sans": round(pb_, 3),
                               "odds_ratio": round(oh / ob, 2), "taux_global": round(float(t["perte"].mean()), 3)})
    pd.DataFrame(lignes).to_csv(sortie / "calage_mais_seuils.csv", sep=";", index=False)
    log.info("taux global de perte %.3f ; sorties dans %s", prior, sortie)


if __name__ == "__main__":
    main()
