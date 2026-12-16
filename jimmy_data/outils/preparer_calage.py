"""Jeu de données de calage : rendements départementaux 1990-2025 et climat quotidien par département.

Usage :
  python -m jimmy_data.outils.preparer_calage            (après importer_safran et exporter_rendements)
Entrées, dans <JIMMY_DATA_DIR> :
  - brut/rendements_schauberger/data/…/*_RAW.txt : Schauberger et al. 2022, rendements départementaux
    1900-2018 (t/ha), doi 10.5880/PIK.2021.001, CC BY 4.0. Les départements y sont nommés, pas codés.
    On prend RAW et non FILTERED : le fichier FILTERED retire des valeurs extrêmes qui sont réelles (127 couples
    blé 1991-2018, dont 41 en 2016 et 18 en 2003, les pires années), alors que RAW coïncide avec Agreste
    (rapport médian 1,00 sur 834 couples). Filtrer ici créerait un biais de survie dans le calage ;
  - reference/rendements/rendements_departement.csv : Agreste 2010-2025 (q/ha) ;
  - observations/ (SAFRAN) et reference/SAFRAN/france/commune_point.csv : climat quotidien.
Sorties, dans reference/calage/ :
  - rendements_<culture>.csv : code_dept, annee, rendement_q_ha, surface_ha, source. Schauberger jusqu'en 2018,
    Agreste ensuite. Le recoupement 2010-2018 des deux séries est affiché, pas fusionné silencieusement ;
  - climat_departement_quotidien.parquet : code_dept, date, t_min, t_max, t_moy, precip, moyenne des points de
    grille des communes du département (pondérée par le nombre de communes). Une moyenne sur un département
    lisse les extrêmes : le nombre de jours au-dessus d'un seuil y est plus faible qu'en un point.
Ce n'est pas le calage : seulement la préparation, pour que le calage soit rejouable.
"""
import argparse
import logging
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.outils.explorer_jours_toleres import SIMULATION, VARIABLES, charger_observations, moyenne_ponderee
from jimmy_data.stockage import Stockage

log = logging.getLogger(__name__)

FICHIERS_SCHAUBERGER = {"MAIS_GRAIN": "maize_total", "BLE_TENDRE_HIVER": "wheat_winter",
                        "TOURNESOL": "sunflower_total", "COLZA": "rape_winter"}
# Agreste : un seul code par culture, sauf le maïs (total calculé dans exporter_rendements)
CULTURES_AGRESTE = {"MAIS_GRAIN": "MAIS_GRAIN", "BLE_TENDRE_HIVER": "BLE_TENDRE_HIVER", "TOURNESOL": "TOURNESOL",
                    "COLZA": "COLZA"}
# code → nom tel qu'écrit par Schauberger (sans accents, « _ » pour les espaces et tirets)
NOMS = {
    "01": "Ain", "02": "Aisne", "03": "Allier", "04": "Alpes_de_Haute_Provence", "05": "Hautes_Alpes",
    "06": "Alpes_Maritimes", "07": "Ardeche", "08": "Ardennes", "09": "Ariege", "10": "Aube", "11": "Aude",
    "12": "Aveyron", "13": "Bouches_du_Rhone", "14": "Calvados", "15": "Cantal", "16": "Charente",
    "17": "Charente_Maritime", "18": "Cher", "19": "Correze", "2A": "Corse_du_Sud", "2B": "Haute_Corse",
    "21": "Cote_d_Or", "22": "Cotes_d_Armor", "23": "Creuse", "24": "Dordogne", "25": "Doubs", "26": "Drome",
    "27": "Eure", "28": "Eure_et_Loir", "29": "Finistere", "30": "Gard", "31": "Haute_Garonne", "32": "Gers",
    "33": "Gironde", "34": "Herault", "35": "Ille_et_Vilaine", "36": "Indre", "37": "Indre_et_Loire",
    "38": "Isere", "39": "Jura", "40": "Landes", "41": "Loir_et_Cher", "42": "Loire", "43": "Haute_Loire",
    "44": "Loire_Atlantique", "45": "Loiret", "46": "Lot", "47": "Lot_et_Garonne", "48": "Lozere",
    "49": "Maine_et_Loire", "50": "Manche", "51": "Marne", "52": "Haute_Marne", "53": "Mayenne",
    "54": "Meurthe_et_Moselle", "55": "Meuse", "56": "Morbihan", "57": "Moselle", "58": "Nievre", "59": "Nord",
    "60": "Oise", "61": "Orne", "62": "Pas_de_Calais", "63": "Puy_de_Dome", "64": "Pyrenees_Atlantiques",
    "65": "Hautes_pyrenees", "66": "Pyrenees_Orientales", "67": "Bas_Rhin", "68": "Haut_Rhin", "69": "Rhone",
    "70": "Haute_Saone", "71": "Saone_et_Loire", "72": "Sarthe", "73": "Savoie", "74": "Haute_Savoie",
    "75": "Paris", "76": "Seine_Maritime", "77": "Seine_et_Marne", "78": "Yvelines", "79": "Deux_Sevres",
    "80": "Somme", "81": "Tarn", "82": "Tarn_et_Garonne", "83": "Var", "84": "Vaucluse", "85": "Vendee",
    "86": "Vienne", "87": "Haute_Vienne", "88": "Vosges", "89": "Yonne", "90": "Territoire_de_Belfort",
    "91": "Essonne", "92": "Hauts_de_Seine", "93": "Seine_Saint_Denis", "94": "Val_de_Marne", "95": "Val_d_Oise",
}


def cle(nom: str) -> str:
    """Compare des noms sans tenir compte de la casse, des accents ni de la ponctuation."""
    sans_accent = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sans_accent.lower())


def lire_schauberger(chemin: Path) -> pd.DataFrame:
    """code_dept, annee, rendement_q_ha, surface_ha ; les noms hors liste (ancienne Seine) sont écartés."""
    df = pd.read_csv(chemin, sep=";", na_values=["NA"], encoding="utf-8")
    par_nom = {cle(n): c for c, n in NOMS.items()}
    df["code_dept"] = df["department"].map(lambda n: par_nom.get(cle(str(n))))
    ecartes = sorted(df.loc[df["code_dept"].isna(), "department"].unique())
    if ecartes:
        log.info("noms écartés (hors départements actuels) : %s", ecartes)
    df = df.dropna(subset=["code_dept"])
    return pd.DataFrame({"code_dept": df["code_dept"], "annee": df["year"].astype(int),
                         "rendement_q_ha": df["yield"] * 10.0, "surface_ha": df["area"],
                         "source": "SCHAUBERGER"}).dropna(subset=["rendement_q_ha"])


def rendements(racine: Path, culture: str, variante: str = "RAW") -> pd.DataFrame:
    dossier = next((racine / "brut" / "rendements_schauberger" / "data").glob(f"*/*{variante}"))
    s = lire_schauberger(dossier / f"{FICHIERS_SCHAUBERGER[culture]}_data_1900-2018_{variante}.txt")
    a = pd.read_csv(racine / "reference" / "rendements" / "rendements_departement.csv", sep=";",
                    dtype={"code_dept": str})
    a = a[a["culture"] == CULTURES_AGRESTE[culture]].dropna(subset=["rendement_q_ha"])
    a = a.assign(source="AGRESTE")[["code_dept", "annee", "rendement_q_ha", "surface_ha", "source"]]
    commun = s.merge(a, on=["code_dept", "annee"], suffixes=("_s", "_a"))
    if len(commun):
        rapport = (commun["rendement_q_ha_a"] / commun["rendement_q_ha_s"]).median()
        corr = np.corrcoef(commun["rendement_q_ha_s"], commun["rendement_q_ha_a"])[0, 1]
        log.info("%s, recoupement 2010-2018 : %d couples, rapport médian Agreste/Schauberger %.3f, corrélation %.3f",
                 culture, len(commun), rapport, corr)
    # Les deux séries ne mesurent pas toujours la même chose (maïs : Schauberger compte plus de surface dans le
    # Sud, probablement semences et autres maïs). Pour éviter une marche artificielle en 2019, le rendement
    # Agreste d'un département dont le rapport médian s'écarte de plus de 3 % est ramené à la définition de
    # Schauberger, avec au moins 5 années de recoupement ; la ligne est marquée AGRESTE_RECALE.
    rapports = (commun.assign(r=commun["rendement_q_ha_a"] / commun["rendement_q_ha_s"]).groupby("code_dept")["r"]
                .agg(["median", "count"]))
    a = a.copy()
    a["recale"] = False
    for dept, (rapport, n) in rapports.iterrows():
        if n >= 5 and abs(rapport - 1) > 0.03:
            sel = a["code_dept"] == dept
            a.loc[sel, "rendement_q_ha"] = a.loc[sel, "rendement_q_ha"] / rapport
            a.loc[sel, "source"] = "AGRESTE_RECALE"
    log.info("%s : %d départements recalés sur Schauberger", culture, int((a.groupby("code_dept")["source"].first()
                                                                            == "AGRESTE_RECALE").sum()))
    return pd.concat([s[s["annee"] <= 2018], a[a["annee"] > 2018].drop(columns="recale")]).sort_values(
        ["code_dept", "annee"])


def climat_departements(racine: Path) -> pd.DataFrame:
    communes = pd.read_csv(racine / "reference" / "SAFRAN" / "france" / "commune_point.csv", sep=";",
                           dtype={"code_dept": str})
    matrice = communes.groupby(["code_dept", "id_point"]).size().unstack(fill_value=0)
    ids, depts, poids = list(matrice.columns), list(matrice.index), matrice.to_numpy(float)
    dates, clim = charger_observations(Stockage(racine / "observations"), ids)
    blocs = []
    for k, jour in enumerate(dates):
        blocs.append(pd.DataFrame({"code_dept": depts, "date": jour,
                                   **{v: moyenne_ponderee(clim[v][k], poids) for v in VARIABLES}}))
    return pd.concat(blocs, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--cultures", nargs="*", default=list(FICHIERS_SCHAUBERGER))
    ap.add_argument("--sans-climat", action="store_true")
    args = ap.parse_args()
    configurer_logs()
    racine = Path(args.donnees)
    sortie = racine / "reference" / "calage"
    sortie.mkdir(parents=True, exist_ok=True)
    for culture in args.cultures:
        r = rendements(racine, culture)
        r.to_csv(sortie / f"rendements_{culture}.csv", sep=";", index=False)
        log.info("%s : %d lignes, %d départements, %d-%d", culture, len(r), r["code_dept"].nunique(),
                 r["annee"].min(), r["annee"].max())
    if not args.sans_climat:
        c = climat_departements(racine)
        c.to_parquet(sortie / "climat_departement_quotidien.parquet", index=False)
        log.info("climat : %d lignes, %d départements, %s à %s", len(c), c["code_dept"].nunique(),
                 c["date"].min().date(), c["date"].max().date())


if __name__ == "__main__":
    main()
