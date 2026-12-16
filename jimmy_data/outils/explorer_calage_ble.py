"""Exploration du calage sur les rendements : BLÉ TENDRE D'HIVER, gel, chaleur et pluie par stade (campagnes 1991-2025).

Ce n'est PAS le référentiel : ce sont des essais pour choisir la forme du score et du seuil par stade, comme
`explorer_calage_mais` (même méthode, mêmes validations, mêmes sorties), adaptés à une culture d'hiver.
Usage (après preparer_calage) :
  python -m jimmy_data.outils.explorer_calage_ble [--semis 10 20] [--lib CHEMIN_SKLEARN]
Entrées : reference/calage/climat_departement_quotidien.parquet et rendements_BLE_TENDRE_HIVER.csv
(Schauberger et al. 2022, fichier RAW, jusqu'en 2018 ; Agreste ensuite). Toutes les données sont sourcées ;
aucun rendement n'est inventé. Les rares trous de Schauberger avant 2019 sont comblés par Agreste (AGRESTE_COMBLE).
Sorties, dans reference/calage/ : calage_ble_variables.parquet, calage_ble_modeles.csv, calage_ble_comparaisons.csv,
calage_ble_seuils.csv.

Différences avec le maïs :
  - le semis est à l'automne de l'année précédente (campagne N = semis en octobre N-1, récolte en juillet N) ;
  - les stades viennent de CALENDRIERS["BLE_TENDRE_HIVER"] : degrés-jours depuis le semis, formule « moyenne
    plafonnée » (min(t_moy, 25) - 0), levée non séparée : épi 1 cm 1100, épiaison 2000, fin de floraison 2145,
    maturité 2800 (Chambres d'agriculture Pays de la Loire-Bretagne ; INRAE) ;
  - fenêtres : HIV (semis à épi 1 cm), MONT (montaison, épi 1 cm à épiaison), FEC (épiaison à fin de floraison),
    REM (remplissage, fin de floraison à maturité), CYC (tout le cycle) ;
  - seuils du jour essayés : gel -4 °C (ARVALIS, à partir d'épi 1 cm), -2 et 0 ; chaleur 25 °C (échaudage, Gate et
    al. OCL 2008), 28, 30 (fécondation) et 32.
Cible : « perte » = rendement d'au moins 10 % sous la tendance du département (polynôme de degré 2, 1990-2025).
Validation : une année laissée de côté, et un bloc géographique de départements laissé de côté.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.preparer_calage import rendements as rendements_schauberger_agreste
from jimmy_data.outils.explorer_calage_mais import auc, blocs_geographiques, grille, prevoir
from jimmy_data.outils.explorer_jours_toleres import CALENDRIERS, degres_jours

log = logging.getLogger(__name__)

CAL = CALENDRIERS["BLE_TENDRE_HIVER"]
SEUILS_CHAUD = [25.0, 28.0, 30.0, 32.0]
SEUILS_GEL = [0.0, -2.0, -4.0, -6.0]
FENETRES = {"HIV": ("semis", "epi1cm"), "MONT": ("epi1cm", "epiaison"), "FEC": ("epiaison", "fin_floraison"),
            "REM": ("fin_floraison", "maturite")}
PERTE = -10.0                  # % sous la tendance
SURFACE_MIN, ANNEES_MIN = CAL["surface"], 20


def _nom(s: float) -> str:
    return f"{abs(int(s))}"


def variables_annee(cube: dict[str, np.ndarray], i0: int, i1: int) -> dict[str, np.ndarray]:
    """Indicateurs par département pour le cycle commençant à la ligne i0 (semis) et s'arrêtant avant i1."""
    c = {v: t[i0:i1] for v, t in cube.items()}
    cumul = np.cumsum(degres_jours(c, CAL["formule"], CAL["base"], CAL["plafond"]), axis=0)
    jours = len(cumul)
    debut = {"semis": np.zeros(cumul.shape[1], int)}
    for nom, seuil in CAL["bornes"].items():
        debut[nom] = (cumul < seuil).sum(axis=0)           # jours avant d'atteindre le cumul
    sortie = {"mature": (debut["maturite"] < jours).astype(float)}
    rang = np.arange(jours)[:, None]
    precip = np.nan_to_num(c["precip"])
    fen = dict(FENETRES)
    fen["CYC"] = ("semis", "maturite")
    for w, (de, a) in fen.items():
        dans = (rang >= debut[de]) & (rang < np.minimum(debut[a], jours))
        sortie[f"jours_{w}"] = dans.sum(axis=0).astype(float)
        sortie[f"P_{w}"] = np.where(dans, precip, 0).sum(axis=0)
        sortie[f"pluvieux_{w}"] = (dans & (precip >= 1.0)).sum(axis=0).astype(float)
        for s in SEUILS_CHAUD:
            sortie[f"chaud{_nom(s)}_{w}"] = (dans & (c["t_max"] >= s)).sum(axis=0).astype(float)
        for s in SEUILS_GEL:
            sortie[f"gel{_nom(s)}_{w}"] = (dans & (c["t_min"] <= s)).sum(axis=0).astype(float)
    return sortie


def completer_rendements(racine: Path) -> pd.DataFrame:
    """Schauberger (<= 2018) + Agreste (> 2018), puis les trous de Schauberger <= 2018 comblés par Agreste.
    Correction de l'audit du 03/12 : sans cela, 2016 (pire récolte récente) perdait 40 départements sur 95, dont
    l'Eure-et-Loir et le Loiret. Les lignes comblées sont marquées AGRESTE_COMBLE ; Agreste est ramené à la
    définition de Schauberger quand le rapport médian du département s'en écarte de plus de 3 % (comme preparer_calage)."""
    base = rendements_schauberger_agreste(racine, "BLE_TENDRE_HIVER")
    a = pd.read_csv(racine / "reference" / "rendements" / "rendements_departement.csv", sep=";",
                    dtype={"code_dept": str})
    a = a[(a["culture"] == "BLE_TENDRE_HIVER") & (a["annee"] <= 2018)].dropna(subset=["rendement_q_ha"])
    commun = base.merge(a, on=["code_dept", "annee"], suffixes=("_s", "_a"))
    rap = (commun["rendement_q_ha_a"] / commun["rendement_q_ha_s"]).groupby(commun["code_dept"]).agg(["median", "count"])
    a = a.merge(base[["code_dept", "annee"]], on=["code_dept", "annee"], how="left", indicator=True)
    a = a[a["_merge"] == "left_only"].copy()
    for dept, g in a.groupby("code_dept"):
        if dept in rap.index and rap.loc[dept, "count"] >= 5 and abs(rap.loc[dept, "median"] - 1) > 0.03:
            a.loc[g.index, "rendement_q_ha"] = g["rendement_q_ha"] / rap.loc[dept, "median"]
    a = a.assign(source="AGRESTE_COMBLE")[["code_dept", "annee", "rendement_q_ha", "surface_ha", "source"]]
    log.info("%d couples département × année comblés par Agreste (<= 2018)", len(a))
    return pd.concat([base, a]).sort_values(["code_dept", "annee"])


def anomalies(rend: pd.DataFrame) -> pd.DataFrame:
    """Écart (%) à la tendance quadratique du département, ajustée SANS l'année évaluée (pas de fuite)."""
    sorties = []
    for dept, g in rend.groupby("code_dept"):
        g = g.dropna(subset=["rendement_q_ha"]).reset_index(drop=True)
        if g["annee"].nunique() < ANNEES_MIN or g["surface_ha"].median() < SURFACE_MIN:
            continue
        x = (g["annee"] - 2007.5).to_numpy()
        y = g["rendement_q_ha"].to_numpy()
        tend = np.array([np.polyval(np.polyfit(np.delete(x, k), np.delete(y, k), 2), x[k]) for k in range(len(g))])
        sorties.append(pd.DataFrame({"code_dept": dept, "annee": g["annee"],
                                     "anomalie": 100 * (y - tend) / tend}))
    return pd.concat(sorties, ignore_index=True)


def construire(racine: Path, semis: tuple[int, int]) -> pd.DataFrame:
    climat = pd.read_parquet(racine / "reference" / "calage" / "climat_departement_quotidien.parquet")
    dates, depts, cube = grille(climat)
    rend = completer_rendements(racine)
    rend = rend[rend["annee"].between(1990, 2025)]
    ano = anomalies(rend)
    lignes = []
    for annee in range(1991, 2026):            # semis à l'automne de l'année précédente : le climat commence en 1990
        d0, d1 = pd.Timestamp(annee - 1, *semis), pd.Timestamp(annee, 8, 31)
        v = variables_annee(cube, dates.get_loc(d0), dates.get_loc(d1) + 1)
        lignes.append(pd.DataFrame({"code_dept": depts, "annee": annee, **v}))
    base = pd.concat(lignes, ignore_index=True)
    table = ano.merge(base, on=["code_dept", "annee"])
    table["perte"] = (table["anomalie"] <= PERTE).astype(int)
    return table


JEUX = {
    "cumul_cycle": lambda t: ["gel4_CYC", "chaud25_CYC", "P_CYC"],
    "stades_standard": lambda t: ["gel4_HIV", "gel4_MONT", "chaud30_FEC", "chaud25_REM",
                                  "P_HIV", "P_MONT", "P_FEC", "P_REM"],
    "stades_multi_seuils": lambda t: [c for c in t.columns if c.startswith(("chaud", "P_", "gel", "pluvieux_"))
                                      and not c.endswith("_CYC")],
    "stades_froid_seul": lambda t: ["gel0_HIV", "gel2_HIV", "gel4_HIV", "gel0_MONT", "gel2_MONT", "gel4_MONT"],
    "stades_chaleur_seule": lambda t: ["chaud25_FEC", "chaud30_FEC", "chaud25_REM", "chaud30_REM"],
    "stades_pluie_seule": lambda t: ["P_HIV", "P_MONT", "P_FEC", "P_REM"],
}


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
    table.to_parquet(sortie / "calage_ble_variables.parquet", index=False)
    log.info("%d couples département × année, %d départements, taux de perte %.1f %%, cycles arrivés à maturité %.1f %%",
             len(table), table["code_dept"].nunique(), 100 * table["perte"].mean(), 100 * table["mature"].mean())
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
    rng0 = np.random.default_rng(1)
    ans = table["annee"].to_numpy()
    for ligne in resultats:
        p = predictions[(ligne["jeu"], ligne["modele"], "annee")]
        par = [auc(y[ans == a], p[ans == a]) for a in np.unique(ans) if len(set(y[ans == a])) == 2]
        ligne["auc_par_annee_moy"] = round(float(np.mean(par)), 3)
        bs = []
        for _ in range(300):
            tir = rng0.choice(np.unique(ans), len(np.unique(ans)))
            idx = np.concatenate([np.where(ans == t)[0] for t in tir])
            if len(set(y[idx])) == 2:
                bs.append(auc(y[idx], p[idx]))
        ligne["auc_annee_ic95_bas"], ligne["auc_annee_ic95_haut"] = (round(float(np.quantile(bs, q)), 3) for q in (0.025, 0.975))
    pd.DataFrame(resultats).to_csv(sortie / "calage_ble_modeles.csv", sep=";", index=False)

    # Différences entre jeux de variables, intervalle par rééchantillonnage des années
    rng = np.random.default_rng(0)
    annees = np.array(sorted(table["annee"].unique()))
    comparaisons = []
    for a, b, nom in [("stades_standard", "cumul_cycle", "logit_l2"), ("stades_multi_seuils", "stades_standard", "logit_l2"),
                      ("stades_standard", "cumul_cycle", "foret"),
                      ("stades_chaleur_seule", "stades_pluie_seule", "logit_l2"),
                      ("stades_froid_seul", "stades_pluie_seule", "logit_l2"),
                      ("stades_froid_seul", "stades_chaleur_seule", "logit_l2")]:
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
    pd.DataFrame(comparaisons).to_csv(sortie / "calage_ble_comparaisons.csv", sep=";", index=False)

    # Taux de perte selon le nombre de jours de stress, par stade et par période
    lignes = []
    prior = table["perte"].mean()
    colonnes = ["gel4_HIV", "gel2_HIV", "gel4_MONT", "gel2_MONT", "gel0_MONT", "chaud25_FEC", "chaud30_FEC",
                "chaud25_REM", "chaud28_REM", "chaud30_REM", "chaud32_REM"]
    for col in colonnes:
        for periode, masque in [("1991-2025", table["annee"] >= 1991), ("1991-2005", table["annee"] <= 2005),
                                ("2006-2025", table["annee"] >= 2006)]:
            t = table[masque]
            for c in [1, 2, 3, 5, 8, 12, 16, 20, 25]:
                haut, bas = t[t[col] >= c], t[t[col] < c]
                if len(haut) < 15 or len(bas) < 15:
                    continue
                ph, pb_ = haut["perte"].mean(), bas["perte"].mean()
                oh = max(ph, 1e-3) / max(1 - ph, 1e-3)
                ob = max(pb_, 1e-3) / max(1 - pb_, 1e-3)
                lignes.append({"variable": col, "periode": periode, "jours_au_moins": c, "n_avec": len(haut),
                               "taux_perte_avec": round(ph, 3), "taux_perte_sans": round(pb_, 3),
                               "odds_ratio": round(oh / ob, 2), "taux_global": round(float(t["perte"].mean()), 3)})
    pd.DataFrame(lignes).to_csv(sortie / "calage_ble_seuils.csv", sep=";", index=False)
    log.info("taux global de perte %.3f ; sorties dans %s", prior, sortie)


if __name__ == "__main__":
    main()
