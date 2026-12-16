"""Combien de jours de stress par stade sont « normaux », et les rendements en gardent-ils la trace ?

Exploration pour la calibration (tâches T19 et T32, noteConception §5.4). Ce n'est PAS le référentiel : les
sorties sont des propositions à examiner par DATA.

Usage :
  python -m jimmy_data.outils.explorer_jours_toleres      (après importer_safran et exporter_rendements)
Entrées : observations/ (SAFRAN), reference/SAFRAN/france/commune_point.csv, reference/rendements/.
Sorties, dans <JIMMY_DATA_DIR>/reference/referentiel/ :
  - exploration_jours_distribution.csv : par règle, répartition de l'indicateur sur les cycles de 1991-2020, dans
    les départements qui cultivent (surface médiane au-dessus d'un seuil) ;
  - exploration_jours_rendements.csv : par règle, lien avec l'écart de rendement 2010-2025 (tendance retirée).
    Un seuil est choisi sur 2010-2017 puis rejoué sur 2018-2025.
Hypothèses (dates de semis, cumuls de chaque stade) : voir CALENDRIERS. Les stades sont en degrés-jours simples.
Une corrélation n'est pas une cause : maladies, excès d'eau et pratiques ne sont pas vus.
"""
import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.export import ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)

SIMULATION = Simulation("SAFRAN", "SIM2", "OBSERVE")
VARIABLES = ["t_min", "t_max", "t_moy", "precip"]
REFERENCE, CALAGE, VERIFICATION = range(1991, 2021), range(2010, 2018), range(2018, 2026)
ECART_MINIMAL = 3.0           # points de rendement (%) pour parler d'un effet
ANNEES_MIN = 12               # années de rendement pour retirer la tendance d'un département

# culture → semis (mois, jour), formule des degrés-jours, cumuls des bornes, surface minimale (ha), source
CALENDRIERS = {
    "BLE_TENDRE_HIVER": {"semis": (10, 20), "formule": "moyenne", "base": 0.0, "plafond": 25.0, "surface": 5000,
                         "bornes": {"semis": 0, "epi1cm": 950, "epiaison": 1620, "fin_floraison": 1765,
                                    "maturite": 2400},
                         "source": "ARVALIS 2022 (épi 1 cm 650-1250, milieu 950) ; INRAE Clermont (épiaison 1620, "
                                   "floraison +145) ; ARVALIS (maturité = épiaison + 780)"},
    "MAIS_GRAIN": {"semis": (4, 20), "formule": "min_max", "base": 6.0, "plafond": 30.0, "surface": 3000,
                   "bornes": {"levee": 80, "debut_floraison": 780, "fin_floraison": 1080, "maturite": 1850},
                   "source": "Lorgeou (ARVALIS), Perspectives Agricoles n° 309, 2005 : levée 80, floraison 790-1070, "
                             "maturité 1600-2100 (milieu 1850)"},
    "TOURNESOL": {"semis": (4, 10), "formule": "moyenne", "base": 4.8, "plafond": None, "surface": 2000,
                  "bornes": {"levee": 90, "debut_floraison": 776, "floraison": 926, "fin_floraison": 1176,
                             "maturite": 1763},
                  "source": "SUNFLO, Casadebaig et al. 2017 (floraison 836, maturité 1673 après levée, moyennes de 89 "
                            "variétés) ; levée supposée"},
}
# (culture, code, de, à, variable, comparateur, seuil du jour ; comparateur vide = cumul)
REGLES = [
    ("BLE_TENDRE_HIVER", "GEL_MONTAISON", "epi1cm", "epiaison", "t_min", "<=", -4.0),
    ("BLE_TENDRE_HIVER", "CHALEUR_FECONDATION", "epiaison", "fin_floraison", "t_max", ">=", 30.0),
    ("BLE_TENDRE_HIVER", "ECHAUDAGE", "epiaison", "maturite", "t_max", ">", 25.0),
    ("BLE_TENDRE_HIVER", "PLUIE_MONTAISON", "epi1cm", "fin_floraison", "precip", "", None),
    ("BLE_TENDRE_HIVER", "PLUIE_REMPLISSAGE", "fin_floraison", "maturite", "precip", "", None),
    ("MAIS_GRAIN", "CHALEUR_FLORAISON", "debut_floraison", "fin_floraison", "t_max", ">=", 36.0),
    ("MAIS_GRAIN", "CHALEUR_CYCLE", "levee", "maturite", "t_max", ">=", 36.0),
    ("MAIS_GRAIN", "PLUIE_FLORAISON", "debut_floraison", "fin_floraison", "precip", "", None),
    ("MAIS_GRAIN", "PLUIE_CYCLE", "levee", "maturite", "precip", "", None),
    ("TOURNESOL", "CHALEUR_REMPLISSAGE", "floraison", "maturite", "t_moy", ">", 28.0),
    ("TOURNESOL", "PLUIE_FLORAISON", "debut_floraison", "fin_floraison", "precip", "", None),
    ("TOURNESOL", "PLUIE_CYCLE", "levee", "maturite", "precip", "", None),
]
TESTS = {"<=": np.less_equal, "<": np.less, ">=": np.greater_equal, ">": np.greater}


def degres_jours(clim: dict[str, np.ndarray], formule: str, base: float, plafond: float | None) -> np.ndarray:
    """Degrés-jours par jour (tableaux jours × points)."""
    if formule == "min_max":                      # maïs : (Tmin + min(Tmax, plafond)) / 2 - base
        valeur = (clim["t_min"] + np.minimum(clim["t_max"], plafond)) / 2 - base
    else:
        moy = clim["t_moy"] if plafond is None else np.minimum(clim["t_moy"], plafond)
        valeur = moy - base
    return np.maximum(np.nan_to_num(valeur), 0)


def indicateurs(clim: dict[str, np.ndarray], calendrier: dict, regles: list[tuple]) -> dict[str, np.ndarray]:
    """Un cycle par point : {code de règle: valeur par point}, NaN si le stade de fin n'est pas atteint.

    clim commence le jour du semis. Un stade va du jour où son cumul de départ est atteint (inclus) au jour
    où le cumul de fin est atteint (exclu).
    """
    cumul = np.cumsum(degres_jours(clim, calendrier["formule"], calendrier["base"], calendrier["plafond"]), axis=0)
    jours = len(cumul)
    debut = {nom: (cumul < seuil).sum(axis=0) for nom, seuil in calendrier["bornes"].items()}
    rang = np.arange(jours)[:, None]
    sorties = {}
    for _, code, de, a, variable, comparateur, seuil in regles:
        dans = (rang >= debut[de]) & (rang < debut[a])
        if comparateur:
            valeur = (TESTS[comparateur](clim[variable], seuil) & dans).sum(axis=0).astype(float)
        else:
            valeur = np.where(dans, np.nan_to_num(clim[variable]), 0).sum(axis=0, dtype=float)
        sorties[code] = np.where(debut[a] < jours, valeur, np.nan)
    return sorties


def moyenne_ponderee(valeurs: np.ndarray, poids: np.ndarray) -> np.ndarray:
    """Valeurs par point (n) et poids départements × points (d × n) → moyenne par département, sans les NaN."""
    ok = ~np.isnan(valeurs)
    total = poids @ ok.astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(total > 0, (poids @ np.where(ok, valeurs, 0)) / total, np.nan)


def quantiles_ponderes(valeurs: np.ndarray, poids: np.ndarray, q: list[float]) -> list[float]:
    ok = ~np.isnan(valeurs) & (poids > 0)
    v, p = valeurs[ok], poids[ok]
    if not v.size:
        return [np.nan] * len(q)
    ordre = np.argsort(v)
    cumul = np.cumsum(p[ordre]) / p.sum()
    return [float(v[ordre][min(np.searchsorted(cumul, x), v.size - 1)]) for x in q]


def anomalies(rendements: pd.DataFrame, annees_min: int = ANNEES_MIN) -> pd.DataFrame:
    """Écart (%) à la tendance linéaire de chaque département ; départements trop courts écartés."""
    sorties = []
    for dept, g in rendements.dropna(subset=["rendement_q_ha"]).groupby("code_dept"):
        if g["annee"].nunique() < annees_min:
            continue
        pente, origine = np.polyfit(g["annee"], g["rendement_q_ha"], 1)
        tendance = pente * g["annee"] + origine
        sorties.append(pd.DataFrame({"code_dept": dept, "annee": g["annee"],
                                     "anomalie": 100 * (g["rendement_q_ha"] - tendance) / tendance}))
    return pd.concat(sorties) if sorties else pd.DataFrame(columns=["code_dept", "annee", "anomalie"])


def correlation_rang(a: pd.Series, b: pd.Series) -> float:
    if a.nunique() < 2 or b.nunique() < 2:
        return np.nan
    return float(np.corrcoef(a.rank(), b.rank())[0, 1])


def evaluer_seuil(table: pd.DataFrame, cumul: bool) -> dict:
    """table : annee, indicateur, anomalie. Seuil choisi sur le calage, rejoué sur la vérification.

    L'« effet » est l'écart moyen de rendement du côté défavorable (trop de jours ; pour un cumul de pluie,
    trop peu) par rapport à l'autre côté : négatif = rendements plus faibles.
    """
    def effet(t: pd.DataFrame, seuil: float) -> tuple[float, int]:
        mauvais = t["indicateur"] < seuil if cumul else t["indicateur"] > seuil
        if mauvais.sum() < 10 or (~mauvais).sum() < 10:
            return np.nan, int(mauvais.sum())
        return float(t.loc[mauvais, "anomalie"].mean() - t.loc[~mauvais, "anomalie"].mean()), int(mauvais.sum())

    calage = table[table["annee"].isin(CALAGE)]
    verif = table[table["annee"].isin(VERIFICATION)]
    candidats = sorted(set(np.round(calage["indicateur"].quantile(
        [0.1, 0.2, 0.3, 0.4, 0.5] if cumul else [0.5, 0.6, 0.7, 0.8, 0.9]), 1)))
    essais = [(effet(calage, s)[0], s) for s in candidats]
    essais = [(e, s) for e, s in essais if not np.isnan(e)]
    if not essais:
        return {"seuil": "", "effet_calage": "", "effet_verification": "", "n_verification": "",
                "conclusion": "non testable"}
    e_calage, seuil = min(essais)
    e_verif, n = effet(verif, seuil)
    stable = e_calage <= -ECART_MINIMAL and not np.isnan(e_verif) and e_verif <= -ECART_MINIMAL
    return {"seuil": float(seuil), "effet_calage": round(e_calage, 1),
            "effet_verification": "" if np.isnan(e_verif) else round(e_verif, 1), "n_verification": n,
            "conclusion": "retrouvé sur la vérification" if stable else "non concluant"}


def charger_observations(stockage: Stockage, ids: list[str]) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray]]:
    premiere = stockage.lire_serie(SIMULATION, ids[0])
    dates = pd.DatetimeIndex(pd.to_datetime(premiere["date"]))
    clim = {v: np.full((len(dates), len(ids)), np.nan, dtype=np.float32) for v in VARIABLES}
    for k, pid in enumerate(ids):
        s = stockage.lire_serie(SIMULATION, pid)
        if len(s) != len(dates):
            raise ValueError(f"{pid} : {len(s)} jours au lieu de {len(dates)}")
        for v in VARIABLES:
            clim[v][:, k] = s[v].to_numpy(np.float32)
        if (k + 1) % 1000 == 0:
            log.info("%d / %d points lus", k + 1, len(ids))
    return dates, clim


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    args = ap.parse_args()
    configurer_logs()
    racine = Path(args.donnees)
    communes = pd.read_csv(racine / "reference" / "SAFRAN" / "france" / "commune_point.csv", sep=";",
                           dtype={"code_dept": str})
    rendements = pd.read_csv(racine / "reference" / "rendements" / "rendements_departement.csv", sep=";",
                             dtype={"code_dept": str})
    matrice = communes.groupby(["code_dept", "id_point"]).size().unstack(fill_value=0)
    ids, depts = list(matrice.columns), list(matrice.index)
    poids = matrice.to_numpy(float)
    dates, clim = charger_observations(Stockage(racine / "observations"), ids)

    distribution, liens = [], []
    for culture, cal in CALENDRIERS.items():
        regles = [r for r in REGLES if r[0] == culture]
        r = rendements[rendements["culture"] == culture]
        surfaces = r.groupby("code_dept")["surface_ha"].median()
        cultivants = [d for d in depts if surfaces.get(d, 0) >= cal["surface"]]
        poids_culture = poids[[depts.index(d) for d in cultivants]].sum(axis=0)
        par_point = {code: [] for _, code, *_ in regles}
        par_dept = []
        for annee in range(dates[0].year, dates[-1].year + 1):
            semis_an = annee - 1 if cal["semis"][0] >= 8 else annee
            d0 = pd.Timestamp(semis_an, *cal["semis"])
            d1 = min(pd.Timestamp(annee, 12, 31), d0 + pd.Timedelta(days=360))
            if d0 < dates[0] or d1 > dates[-1]:
                continue
            i, j = dates.get_loc(d0), dates.get_loc(d1) + 1
            valeurs = indicateurs({v: t[i:j] for v, t in clim.items()}, cal, regles)
            for code, x in valeurs.items():
                if annee in REFERENCE:
                    par_point[code].append(x)
                par_dept.append(pd.DataFrame({"code": code, "annee": annee, "code_dept": depts,
                                              "indicateur": moyenne_ponderee(x, poids)}))
        par_dept = pd.concat(par_dept)
        ecarts = anomalies(r[r["code_dept"].isin(cultivants)])
        for _, code, de, a, variable, comparateur, seuil in regles:
            x = np.concatenate(par_point[code])
            w = np.tile(poids_culture, len(par_point[code]))
            q = quantiles_ponderes(x, w, [0.5, 0.75, 0.9, 0.95])
            atteint = (w * ~np.isnan(x)).sum() / w.sum()
            avec = (w * (np.nan_to_num(x) > 0)).sum() / max((w * ~np.isnan(x)).sum(), 1)
            commun = {"culture": culture, "regle": code, "de": de, "a": a, "variable": variable,
                      "test_jour": f"{comparateur} {seuil}" if comparateur else "cumul (mm)"}
            distribution.append({**commun, "annees": "1991-2020", "n_departements": len(cultivants),
                                 "part_cycles_evalues": round(float(atteint), 3),
                                 "part_avec_au_moins_1": round(float(avec), 3),
                                 **{f"p{int(100 * p)}": round(v, 1) for p, v in zip([0.5, 0.75, 0.9, 0.95], q)},
                                 "source_stades": cal["source"]})
            t = par_dept[par_dept["code"] == code].merge(ecarts, on=["code_dept", "annee"]).dropna()
            par_departement = [correlation_rang(g["indicateur"], g["anomalie"]) for _, g in t.groupby("code_dept")]
            par_departement = [c for c in par_departement if not np.isnan(c)]
            annuel = t.groupby("annee")[["indicateur", "anomalie"]].mean()
            liens.append({**commun, "annees": "2010-2025", "n_departements": t["code_dept"].nunique(),
                          "n_observations": len(t),
                          "correlation_globale": round(correlation_rang(t["indicateur"], t["anomalie"]), 2),
                          "correlation_entre_annees": round(correlation_rang(annuel["indicateur"],
                                                                             annuel["anomalie"]), 2),
                          "correlation_mediane_departements": round(float(np.median(par_departement)), 2)
                          if par_departement else "",
                          "part_departements_negatifs": round(float(np.mean(np.array(par_departement) < 0)), 2)
                          if par_departement else "",
                          **evaluer_seuil(t, cumul=not comparateur)})
        log.info("%s : %d départements", culture, len(cultivants))
    sortie = racine / "reference" / "referentiel"
    ecrire_csv(sortie / "exploration_jours_distribution.csv", distribution, list(distribution[0]))
    ecrire_csv(sortie / "exploration_jours_rendements.csv", liens, list(liens[0]))
    log.info("Écrit dans %s", sortie)


if __name__ == "__main__":
    main()
