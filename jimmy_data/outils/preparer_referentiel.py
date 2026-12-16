"""Référentiel phénologique CANDIDAT au format des tables dim_culture, dim_stade et regle_stade.

Usage :
  python -m jimmy_data.outils.preparer_referentiel      (après importer_safran et exporter_rendements)
Sorties, dans <JIMMY_DATA_DIR>/reference/referentiel/candidat/ :
  - referentiel_candidat.sql : INSERT à charger après 01_schema.sql ;
  - regles_candidates.csv : une ligne par règle, avec la source, les désaccords et ce qui est supposé.

methode_obtention est vide pour les relevés repris du J1 (méthode non consignée).
TOUTES les lignes sont est_test = true. Seules les règles de RELUES et les cultures de CULTURES_RELUES (avec leurs
stades) ont source_type, verifie_par et date_verif. L'application ne doit donc rien présenter comme sourcé. C'est un
point de départ à relire par DATA, utilisable pour développer le moteur.

seuil_stade (jours tolérés) n'a AUCUNE source : il est calculé, comme la valeur dépassée par un cycle sur dix en
1991-2020 (SAFRAN) dans les départements qui cultivent. Quand cette valeur vaut 0, seuil_stade = 0,5 avec des
marges absolues : avec seuil_stade = 0, la formule de noteConception §5.1 classe RISQUE un stade sans aucun jour.
Colza absent : ses stades dépendent du froid hivernal et de la longueur du jour, aucun cumul simple n'a été trouvé.
"""
import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data.export import ecrire_csv
from jimmy_data.outils import explorer_jours_toleres as ex
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.stockage import Stockage

log = logging.getLogger(__name__)

ARVALIS = "https://www.arvalis.fr/infos-techniques/"
# Décision B5 du 04/12/2026 : blé resourcé sans AgriClim (introuvable en ligne). Liens testés le 04/12/2026.
BLE_STADES = ("INRAE Clermont-Ferrand (UMR 1095), « Étude d'une longue série de données météo » : épiaison à 1620 dj "
              "depuis le semis (Étoile de Choisy, 2012), floraison = épiaison + 145 dj, maturité = épiaison + 780 dj ; "
              "ARVALIS, « Blé tendre : le stade épi 1 cm approche » (2022) : « Les besoins varient de 650°C à 1250°C "
              "(base 0°C) » ; ARVALIS, « Céréales à paille et canicule » : « La maturité physiologique est atteinte "
              "vers 780°Cj après l'épiaison »",
              "https://umr1095.clermont.hub.inrae.fr/content/download/5480/71978?version=1", "EXTRACTION_IA")
LIVRE = ("Beaudoin et al., STICS soil-crop model, Quae 2023, tableau 15.17, p. 356 (tmaxremp, Corn)",
         "https://doi.org/10.35690/978-2-7592-3679-4", "FICHIER_MODELE")
BLE_STICS = ("Gawinowski et al., variétés de blé dans STICS (tgel…, tletale), INRAE et Arvalis",
             "https://doi.org/10.57745/FDPIXY", "FICHIER_MODELE")

# Le gel n'est pas calibré par Gawinowski et al. : leurs fichiers reprennent le blé générique du livre.
LIVRE_BLE = ("Gel non calibré dans cette étude, même valeur dans le livre STICS (Beaudoin et al., Quae 2023), "
             "tableau 15.20, p. 364, Wheat")

# Une culture : champs de dim_culture, puis les stades (nom, BBCH début, BBCH fin, degrés-jours depuis le début)
# formule de la source -> dim_culture.methode_dj (noteConception §4) ; sans plafond : SIMPLE
METHODE_DJ = {"moyenne": "PLAFOND", "min_max": "MIN_MAX"}

CULTURES = {
    "BLE_TENDRE_HIVER": {
        "nom": "Blé tendre d'hiver", "saison": "HIVER", "type_varietal": "non choisi (modèle régional Ouest)",
        "t_base": 0.0, "t_plafond": 25.0, "semis_min": 274, "semis_max": 334, "duree_max_cycle": 330,
        "formule": "moyenne", "semis": (10, 20), "surface": 5000, "source": BLE_STADES,
        "suppose": "épi 1 cm au milieu de la fourchette ARVALIS 650-1250 (950) ; épiaison 1620 depuis le semis = valeur "
                   "d'Étoile de Choisy (la plus haute somme observée à Clermont), sans le frein de vernalisation et de "
                   "photopériode que la source ajoute ; maturité = épiaison + 780 (ARVALIS, plage 700-850) ; stade "
                   "2 nœuds non sourcé, donc fusionné dans la montaison ; durée maximale ; plage de semis "
                   "« octobre-novembre » (relevé J1)",
        "stades": [("Semis à épi 1 cm", 0, 30, 950), ("Épi 1 cm à épiaison", 30, 55, 670),
                   ("Épiaison à maturité physiologique", 55, 89, 780)],
    },
    "MAIS_GRAIN": {
        "nom": "Maïs grain", "saison": "PRINTEMPS", "type_varietal": "non choisi (milieu de fourchette)",
        "t_base": 6.0, "t_plafond": 30.0, "semis_min": 105, "semis_max": 135, "duree_max_cycle": 210,
        "formule": "min_max", "semis": (4, 20), "surface": 3000,
        "source": ("Lorgeou (ARVALIS), Perspectives Agricoles n° 309, février 2005, p. 66 et suivantes",
                   "https://www.perspectives-agricoles.com/sites/default/files/imported_files/"
                   "309_624182783890695089.pdf", "EXTRACTION_IA"),
        "suppose": "milieux de fourchettes (semis-floraison 790 à 1070 : 930 ; semis-32 % d'eau du grain 1600 à 2100 : "
                   "1850) ; floraison élargie à ±150 degrés-jours ; durée maximale ; plage de semis ; degrés-jours "
                   "(Tmin + min(Tmax, 30)) / 2 - 6, que la méthode MIN_MAX de dim_culture.methode_dj décrit",
        "stades": [("Semis à levée", 0, 9, 80), ("Levée à début floraison", 9, 61, 700),
                   ("Floraison", 61, 69, 300), ("Remplissage à maturité", 69, 89, 770)],
    },
    "TOURNESOL": {
        "nom": "Tournesol", "saison": "PRINTEMPS", "type_varietal": "précoce à mi-précoce",
        "t_base": 4.8, "t_plafond": None, "semis_min": 84, "semis_max": 120, "duree_max_cycle": 200,
        "formule": "moyenne", "semis": (4, 10), "surface": 2000,
        "source": ("Casadebaig et al. (2017), arXiv 1701.00987, tableau 2 : TDF1 765-907 (moyenne 836) et TDM3 "
                   "1538-1831 (moyenne 1673), depuis la levée, en °C.j, observés sur 89 variétés phénotypées depuis "
                   "2008 ; mêmes bornes chez Picheny et al. (2015), tableau 1, p. 4 ; base 4,8 : Mangin et al., arXiv "
                   "1705.06447, p. 5",
                   "https://arxiv.org/pdf/1701.00987", "EXTRACTION_IA"),
        "suppose": "levée à 90 degrés-jours ; moyennes des 89 variétés (836 ; 1673 = 836 + 837) ; durée maximale ; "
                   "plage de semis (relevé J1)",
        "stades": [("Semis à levée", 0, 9, 90), ("Levée à floraison", 9, 65, 836),
                   ("Floraison à maturité", 65, 89, 837)],
    },
}


def R(culture, ordre, code, variable, comparateur, seuil_jour, statut, source, note, eliminatoire=False,
      plafond_risque=False):
    return {"culture": culture, "ordre": ordre, "code": code, "variable": variable, "comparateur": comparateur,
            "seuil_jour": seuil_jour, "statut_source": statut, "source": source, "note": note,
            "eliminatoire": eliminatoire, "plafond_risque": plafond_risque, "famille": "CHALEUR" if comparateur.startswith(">") else "FROID"}


REGLES = [
    R("BLE_TENDRE_HIVER", 1, "GEL", "t_min", "<=", -10.0, "CONTRADICTOIRE", BLE_STICS,
      "STICS : 10 % de dégâts sur le feuillage juvénile ; à la levée STICS donne -4. ARVALIS, « L'endurcissement "
      "détermine la tolérance au gel des céréales » (08/02/2018) : « - 6°C » sans endurcissement, résistance maximale "
      "« - 12°C pour les variétés les moins résistantes et - 32°C » pour les plus résistantes, au plus -8 à la levée ; "
      "ARVALIS, « Froid sur céréales » (02/05/2024) : « < -12 à -15°C » au tallage. Valeur retenue : -10, entre les "
      "valeurs ARVALIS non endurci et endurci. " + LIVRE_BLE + " (tgeljuv10)"),
    R("BLE_TENDRE_HIVER", 1, "GEL_LETAL", "t_min", "<=", -25.0, "UNIQUE", BLE_STICS,
      "température létale de la plante. " + LIVRE_BLE + " (tletale)", True),
    R("BLE_TENDRE_HIVER", 2, "GEL_MONTAISON", "t_min", "<=", -4.0, "VERIFIEE",
      ("ARVALIS, Blé tendre : le stade épi 1 cm approche (2022)", ARVALIS + "ble-tendre-le-stade-epi-1-cm-approche",
       "EXTRACTION_IA"),
      "la page donne « en dessous de -4°C à -5°C » à partir d'épi 1 cm, sans stade précis ; valeur retenue : -4, "
      "borne haute ; STICS (feuillage adulte, 10 %) : -4,5 ; ARVALIS, « Froid courant montaison » (25/04/2024) : "
      "« en-dessous de -2°C environ » autour de la dernière feuille pointante, et « Froid sur céréales » (02/05/2024) : "
      "« de -5 / -7°C à épi 1 cm, à progressivement 0°C vers floraison ». Décidé le 04/12/2026 : -4 gardé, risque de "
      "fin de stade sous-estimé. Stades épi 1 cm-2 nœuds et 2 nœuds-épiaison fusionnés le 04/12/2026 (2 nœuds non "
      "sourcé), même règle sur les deux"),
    R("BLE_TENDRE_HIVER", 3, "GEL_FLORAISON", "t_min", "<=", -4.5, "CONTRADICTOIRE", BLE_STICS,
      "STICS : 10 % de dégâts sur les grains (tgelflo10) ; ARVALIS : 0. Valeur retenue : -4,5 ; "
      "le risque est peut-être sous-estimé. " + LIVRE_BLE + " (tgelflo10) ; vaut à partir de la floraison, notre stade "
      "commence à l'épiaison ; ARVALIS, « Froid sur céréales » (02/05/2024) : « progressivement 0°C vers floraison », "
      "mais « des températures à -1°C/0°C n'ont pas provoqué de dégâts » avec un bon rayonnement. Décidé le "
      "04/12/2026 : -4,5 gardé, écart avec ARVALIS noté"),
    R("BLE_TENDRE_HIVER", 3, "ECHAUDAGE", "t_max", ">", 25.0, "VERIFIEE",
      ("Gate, Blondlot, Gouache, Deudon, Vignier (ARVALIS), OCL vol. 15 n° 5, 2008, p. 333-334 : jours où la "
       "température maximale excède 25 °C entre l'épiaison et la maturité physiologique (« jours échaudants »)",
       "https://www.ocl-journal.org/fr/articles/ocl/pdf/2008/05/ocl2008155p332.pdf", "EXTRACTION_IA"),
      "même période que notre stade (épiaison à maturité physiologique) ; c'est un indicateur de risque (nombre "
      "de jours), pas un seuil de dégâts ; STICS arrête le remplissage au-delà de 38 sur la température maximale de "
      "la plante"),
    R("MAIS_GRAIN", 2, "GEL", "t_min", "<=", 0.0, "UNIQUE",
      ("ARVALIS, fiche accident « Gel, de la levée à 8-10 feuilles » (maïs)",
       "https://fiches.arvalis-infos.fr/fiche_accident/fiches_accidents.php?mode=fa&type_cul=3&type_acc=5&id_acc=154",
       "EXTRACTION_IA"),
      "« Une température de 0°C au thermomètre sous abri peut correspondre à – 2°C au champ » ; la fiche ne pose pas 0 "
      "comme seuil de dégâts, c'est notre interprétation ; apex protégé sous le sol jusqu'à 5-6 feuilles, exposé "
      "ensuite ; autre page ARVALIS (2020) : sensible jusqu'à 6-8 feuilles ; stade non séparé ; STICS ne simule pas "
      "le gel du maïs"),
    R("MAIS_GRAIN", 3, "CHALEUR_FLORAISON", "t_max", ">=", 36.0, "VERIFIEE",
      ("ARVALIS, Canicule et maïs (2026)", ARVALIS + "canicule-et-mais-la-meteo-de-mi-juillet-va-etre-determinante",
       "EXTRACTION_IA"),
      "même page : « La gravité de ce type d'accident devient importante au-delà de 38°C »"),
    R("MAIS_GRAIN", 4, "ARRET_REMPLISSAGE", "t_max", ">", 40.0, "CONTRADICTOIRE", LIVRE,
      "température maximale de la plante ; le fichier maisopti donne 33,6. Valeur retenue : 40, publiée dans le "
      "livre ; maisopti est un fichier d'exemple non confirmé"),
    R("MAIS_GRAIN", 4, "GEL_AUTOMNE", "t_min", "<=", -2.0, "VERIFIEE",
      ("Nielsen (Purdue University), Frost or Freeze Damage to Immature Corn",
       "https://agry.purdue.edu/ext/corn/news/timeless/FrostFreezeImmatureCorn.html", "EXTRACTION_IA"),
      "« lethal effects of cold temperature on corn occur when air temperatures remain at or below 32ºF for several "
      "hours or perhaps only minutes when temperatures dip to 28ºF (-2.2ºC) » ; Iowa State (Licht et Hurburgh, "
      "07/10/2019) : « A freeze of 28°F or less for a couple hours will result in whole plant death ». Plante tuée "
      "avant maturité : perte de 54 % (grain pâteux), 40 % (denté), 12 % (mi-ligne de lait) selon Purdue ; le moteur "
      "compte ce cycle comme mort (score 0), ce qui surestime la perte en fin de remplissage. Décision A5 du "
      "04/12/2026 : le gel d'automne arrête les cycles trop tardifs", True),
    R("TOURNESOL", 2, "GEL", "t_min", "<=", -1.0, "CONTRADICTOIRE",
      ("STICS V10, prototype tournesol (dépôt SticsRPacks)", "https://github.com/SticsRPacks/SticsRTests",
       "FICHIER_MODELE"),
      "STICS : 10 % de dégâts (90 % à -4) ; AgroParisTech : résiste jusqu'à -7 à -8 en végétation ; NDSU/SDSU "
      "(P-00205-13, 2021, p. 13-2) : cotylédons jusqu'à -3,3 (26 °F), fleurs touchées dès -1,1 (30 °F). "
      "Valeur retenue : -1, proche du seuil à la pollinisation, prudente avant ce stade. Texte NDSU lu par Claude "
      "le 04/12/2026 (chapitre 13, juillet 2021) : « can withstand temperatures down to 26 F » aux cotylédons ; "
      "« most susceptible at the bud (R-4) and pollination stages » ; « Temperatures of 30°F or less can cause "
      "damage »"),
    R("TOURNESOL", 3, "GEL_FLORAISON", "t_min", "<=", -1.0, "UNIQUE",
      ("Berglund et Kandel (NDSU), Sunflower Production, chapitre 13 « Other Pests and Damage », juillet 2021",
       "https://extension.sdstate.edu/sites/default/files/2021-08/P-00205-13.pdf", "EXTRACTION_IA"),
      "pollinisation : « Temperatures of 30°F or less can cause damage to the anthers and stigmas » (-1,1 °C) ; "
      "« 10 to 14 days after petal drying » la plante supporte « 25°F » avec « only minor damage » (-3,9 °C) : le "
      "seuil vaut surtout au début du stade ; gel jamais mortel pour la plante dans cette source"),
    R("TOURNESOL", 3, "CHALEUR", "t_moy", ">", 28.0, "UNIQUE",
      ("Mangin, Casadebaig et al., indicateur de stress thermique du modèle SUNFLO",
       "https://arxiv.org/pdf/1705.06447", "EXTRACTION_IA"),
      "tableau 2, p. 14 : 1[Tm > 28], en jours ; Tm = température moyenne de l'air (p. 5) ; 28 est la limite haute de "
      "l'optimum (photosynthèse réduite au-delà, nulle à 37), pas un seuil de dégâts ; réponse reprise de Villalobos "
      "et al., 1996, non ouvert ; chaleur peu influente sur le rendement dans leurs essais (p. 10). Décision E5 "
      "du 04/12/2026 : la règle est plafonnée à RISQUE (jamais CRITIQUE), puisque la source n'y voit pas un seuil "
      "de dégâts", plafond_risque=True),
]

# Règles dont une PERSONNE a ouvert la source : (culture, ordre, code) -> (verifie_par, date_verif,
# source_type).
# Ne jamais y mettre une lecture faite par une IA.
RELUES = {
    ("BLE_TENDRE_HIVER", 1, "GEL"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("BLE_TENDRE_HIVER", 1, "GEL_LETAL"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("BLE_TENDRE_HIVER", 3, "GEL_FLORAISON"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("BLE_TENDRE_HIVER", 2, "GEL_MONTAISON"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("BLE_TENDRE_HIVER", 3, "ECHAUDAGE"): ("Lord", "2026-12-04", "PRIMAIRE"),
    ("MAIS_GRAIN", 2, "GEL"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("MAIS_GRAIN", 3, "CHALEUR_FLORAISON"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("MAIS_GRAIN", 4, "ARRET_REMPLISSAGE"): ("Lord", "2026-12-03", "PRIMAIRE"),
    ("TOURNESOL", 3, "CHALEUR"): ("Lord", "2026-12-03", "SECONDAIRE"),
    # Terres Inovia lu dans l'article Terre-net du 24/06/2026 : source secondaire (relu par Lord le 04/12/2026)
    ("TOURNESOL", 2, "EAU_VEGETATIVE"): ("Lord", "2026-12-04", "SECONDAIRE"),
    # NDSU/SDSU, Sunflower Production ch. 13 (2021), relu par Lord le 04/12/2026 ; pas GEL du stade 2 (source STICS)
    ("TOURNESOL", 3, "GEL_FLORAISON"): ("Lord", "2026-12-04", "PRIMAIRE"),
}
# Idem pour une culture et tous ses stades : même source, même relecture.
CULTURES_RELUES = {"MAIS_GRAIN": ("Lord", "2026-12-03", "PRIMAIRE"),
                   # stades du blé resourcés (B5) : INRAE Clermont, ARVALIS épi 1 cm, ARVALIS maturité, relus le 04/12
                   "BLE_TENDRE_HIVER": ("Lord", "2026-12-04", "PRIMAIRE"),
                   "TOURNESOL": ("Lord", "2026-12-04", "SECONDAIRE")}


def tracabilite(relue) -> dict:
    """Colonnes de relecture, absentes tant que personne n'a relu."""
    return dict(zip(("verifie_par", "date_verif", "source_type"), relue)) if relue else {}


def bornes(stades: list[tuple]) -> dict[str, float]:
    """Cumuls depuis le semis : {"s1": 0, …, "fin": total}."""
    cumul, res = 0.0, {}
    for i, (*_, dj) in enumerate(stades, 1):
        res[f"s{i}"] = cumul
        cumul += dj
    res["fin"] = cumul
    return res


DUREE_LIMITE = 365     # param_calcul.duree_limite_cycle (décision A5)


def regle_cycle_long(code: str, p90: float) -> dict:
    """Décision A5 (04/12/2026) : un cycle trop long n'est pas tué mais pénalisé (perte de rendement probable).
    Seuil : durée semis-maturité dépassée par un cycle sur dix en 1991-2020 (SAFRAN), comme les autres jours
    tolérés ; marges absolues : OK sous ce seuil, RISQUE jusqu'à +10 %, CRITIQUE au-delà. Calculé, non sourcé."""
    s = float(round(p90))
    return {"culture": code, "ordre": len(CULTURES[code]["stades"]), "code": "CYCLE_LONG", "famille": "CYCLE",
            "variable": None, "comparateur": None, "seuil_jour": None, "agregat": "duree_cycle",
            "seuil_stade": s, "type_marge": "ABSOLUE", "m_risque": 0, "m_critique": round(0.10 * s, 2),
            "m_letal": round(0.25 * s, 2), "eliminatoire": False, "statut_source": "NON_TROUVEE",
            "source": ("Durée du semis à la maturité dépassée par un cycle sur dix en 1991-2020 (SAFRAN), "
                       "calculée par jimmy_data.outils.preparer_referentiel", None, None),
            "note": "décision A5 du 04/12/2026 : un cycle trop long est pénalisé, pas tué ; marges +10 % et +25 % "
                    "supposées"}


def durees_survivantes(code, c, regles, dates, clim, w):
    """Durée semis-maturité (jours) des cycles qui ARRIVENT à maturité avec les règles du référentiel (moteur
    `jimmy_data.moteur`, sans CYCLE_LONG), sur 1991-2020, pour les points cultivés (poids > 0).
    Renvoie les durées (NaN pour les cycles morts, non bouclés ou non évaluables) et leurs poids."""
    from jimmy_data import moteur
    culture = moteur.Culture(
        nom=code, t_base=c["t_base"], t_plafond=c["t_plafond"],
        methode_dj=METHODE_DJ[c["formule"]] if c["t_plafond"] is not None else "SIMPLE",
        stades=[(i, st[0], st[3]) for i, st in enumerate(c["stades"], 1)],
        regles=[moteur.Regle(code=r["code"], stade=r["ordre"], famille=r["famille"], variable=r["variable"],
                             comparateur=r["comparateur"], seuil_jour=r["seuil_jour"], agregat="nb_jours",
                             seuil_stade=r["seuil_stade"], sens="max_tolere", eliminatoire=r["eliminatoire"],
                             type_marge=r["type_marge"],
                             marges=(r["m_risque"], r["m_critique"], r["m_letal"]))
                for r in regles])
    params = {"marge_rel_risque": "0.10", "marge_rel_critique": "0.25", "marge_rel_letal": "0.50",
              "penalite_risque": "0.30", "penalite_critique": "0.70", "stade_calculable_min": "93",
              "stade_reserve_min": "86", "duree_limite_cycle": str(DUREE_LIMITE)}
    debut = dates[0].date()
    semis = []
    for annee in ex.REFERENCE:
        d0 = pd.Timestamp(annee - 1 if c["saison"] == "HIVER" else annee, *c["semis"])
        if d0 >= dates[0]:
            semis.append(dates.get_loc(d0))
    semis = np.array(semis)
    x, ww = [], []
    for k in np.flatnonzero(w > 0):
        s = moteur.serie_contigue(debut, *(clim[v][:, k] for v in ("t_min", "t_max", "t_moy", "precip")))
        r = moteur.simuler(s, culture, semis, params)
        vivant = r.issue <= 2
        x.append(np.where(vivant, r.fin_stade[:, -1] - semis, np.nan))
        ww.append(np.full(len(semis), w[k]))
    return np.concatenate(x), np.concatenate(ww)


# Bilan hydrique (décision B8 du 04/12/2026, précisée le 04/12 : « on a déjà une source ») : seulement là où un
# seuil de satisfaction des besoins en eau est sourcé. Blé et maïs : aucun seuil, la page le signale.
# Kc par stade : FAO-56 tableau 12 (tournesol Kc ini 0,35, mi 1,0-1,15, fin 0,35), constant par stade (supposé :
# stade 2 = moyenne de ini et mi, stade 3 = moyenne pondérée mi/fin) ; p = 0,45 (FAO-56 tableau 22).
EAU = {"TOURNESOL": {"kc": {1: 0.35, 2: 0.72, 3: 0.82}, "p": 0.45}}


def regle_eau_tournesol() -> dict:
    """ETR/ETM sur la phase végétative (levée à floraison). Terres Inovia : au-delà de 70 % des besoins couverts,
    pas de conséquence ; à 50 % ou moins, pertes de l'ordre de 30 %. Marges absolues : OK au-dessus de 0,7, RISQUE
    (pénalité 0,30, soit l'ordre de perte cité) en dessous ; jamais CRITIQUE ni mortel."""
    return {"culture": "TOURNESOL", "ordre": 2, "code": "EAU_VEGETATIVE", "famille": "EAU", "variable": None,
            "comparateur": None, "seuil_jour": None, "agregat": "satisfaction_eau", "sens": "min_requis",
            "seuil_stade": 0.7, "type_marge": "ABSOLUE", "m_risque": 0, "m_critique": 0.7, "m_letal": 0.7,
            "eliminatoire": False, "statut_source": "UNIQUE",
            "source": ("Terres Inovia, cité par Terre-net (24/06/2026), « Coup de chaud sur les tournesols à "
                       "l'approche de la floraison »",
                       "https://www.terre-net.fr/tournesol/article/900370/coup-de-chaud-sur-les-tournesols-a-l-"
                       "approche-de-la-floraison", "EXTRACTION_IA"),
            "note": "« dès lors que plus de 70 % des besoins en eau sont couverts sur la phase végétative [...] il "
                    "n'y a pas de conséquence sur la production » ; « pertes de rendement de l'ordre de 30 % » quand "
                    "la satisfaction ne dépasse pas 50 %. ETR/ETM calculé par le bilan FAO-56 (Allen et al. 1998) : "
                    "ETo de Hargreaves (éq. 52), réservoir plein au semis, réserve utile de la carte des sols "
                    "(INRAE, 0-200 cm), Kc 0,35 / 0,72 / 0,82 (tableau 12, constants par stade, supposés), p = 0,45 "
                    "(tableau 22), pluie entièrement efficace (supposé)"}


def plafonner_risque(t: dict) -> dict:
    """Décision E5 (04/12/2026) : règle qui ne peut donner que OK ou RISQUE. Marges absolues : même limite OK que
    les marges relatives (S - 10 %), puis RISQUE jusqu'à DUREE_LIMITE jours, qu'aucun stade ne dépasse."""
    s = t["seuil_stade"]
    m_r = t["m_risque"] if t["type_marge"] == "ABSOLUE" else round(0.10 * s, 2)
    return {**t, "type_marge": "ABSOLUE", "m_risque": m_r, "m_critique": DUREE_LIMITE, "m_letal": DUREE_LIMITE}


def tolerance(p90: float, eliminatoire: bool) -> dict:
    """seuil_stade et marges. Sans aucun jour « normal » : 0,5 jour et marges absolues (0 jour = OK)."""
    if eliminatoire:
        return {"seuil_stade": 0.5, "type_marge": "ABSOLUE", "m_risque": 0, "m_critique": 0, "m_letal": 0}
    if p90 < 1:
        return {"seuil_stade": 0.5, "type_marge": "ABSOLUE", "m_risque": 0, "m_critique": 1, "m_letal": 2}
    return {"seuil_stade": float(p90), "type_marge": "RELATIVE", "m_risque": None, "m_critique": None,
            "m_letal": None}


def texte(v) -> str:
    """Littéral SQL."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return f"{v:g}"
    return "'" + str(v).replace("'", "''") + "'"


def sql(regles: list[dict]) -> str:
    lignes = ["-- Référentiel CANDIDAT : toutes les lignes sont est_test = true ; seules celles qui portent un relecteur sont relues.",
              "-- Produit par jimmy_data.outils.preparer_referentiel. À charger après 01_schema.sql.",
              "BEGIN;", "SET search_path TO flora;"]
    for code, c in CULTURES.items():
        relue = tracabilite(CULTURES_RELUES.get(code))
        ref, url, methode = c["source"]
        champs = {"nom": c["nom"] + " (candidat)", "type_cycle": "ANNUELLE", "saison": c["saison"],
                  "type_varietal": c["type_varietal"], "t_base": c["t_base"], "t_plafond": c["t_plafond"],
                  "methode_dj": METHODE_DJ[c["formule"]] if c["t_plafond"] is not None else "SIMPLE",
                  "semis_min": c["semis_min"], "semis_max": c["semis_max"], "duree_max_cycle": c["duree_max_cycle"],
                  "source_ref": f"{ref}. Supposé : {c['suppose']}", "source_url": url, "source_type": None,
                  "methode_obtention": methode, **relue, "est_test": True}
        lignes.append(f"INSERT INTO dim_culture ({', '.join(champs)}) VALUES "
                      f"({', '.join(map(texte, champs.values()))});")
        id_culture = f"(SELECT id_culture FROM dim_culture WHERE nom = {texte(champs['nom'])})"
        for ordre, (nom, debut, fin, dj) in enumerate(c["stades"], 1):
            s = {"ordre": ordre, "nom_stade": nom, "bbch_debut": debut, "bbch_fin": fin, "dj_passage": dj,
                 "source_ref": ref, "source_url": url, "methode_obtention": methode, **relue, "est_test": True}
            lignes.append(f"INSERT INTO dim_stade (id_culture, {', '.join(s)}) VALUES "
                          f"({id_culture}, {', '.join(map(texte, s.values()))});")
        # décision B9 (04/12/2026) : profil explicite, poids 1 par famille, en attendant la calibration
        for famille in ("FROID", "CHALEUR", "EAU", "CYCLE"):
            lignes.append(f"INSERT INTO profil_score (id_culture, famille, poids, methode) VALUES "
                          f"({id_culture}, '{famille}', 1, 'DEFAUT');")
    for r in regles:
        nom = CULTURES[r["culture"]]["nom"] + " (candidat)"
        id_stade = (f"(SELECT s.id_stade FROM dim_stade s JOIN dim_culture c USING (id_culture) "
                    f"WHERE c.nom = {texte(nom)} AND s.ordre = {r['ordre']})")
        ref, url, methode = r["source"]
        champs = {k: r[k] for k in ("code", "famille", "variable", "comparateur", "seuil_jour")}
        champs.update(agregat=r.get("agregat", "nb_jours"), seuil_stade=r["seuil_stade"],
                      sens=r.get("sens", "max_tolere"),
                      eliminatoire=r["eliminatoire"], type_marge=r["type_marge"], m_risque=r["m_risque"],
                      m_critique=r["m_critique"], m_letal=r["m_letal"], statut_source=r["statut_source"],
                      source_ref=(f"{ref}. {r['note']}." if r.get("agregat") in ("duree_cycle", "satisfaction_eau")
                                  else
                                  f"Seuil du jour : {ref}. {r['note']}. seuil_stade calculé, non sourcé."),
                      source_url=url, methode_obtention=methode)
        champs.update(tracabilite(RELUES.get((r["culture"], r["ordre"], r["code"]))))
        champs["est_test"] = True
        lignes.append(f"INSERT INTO regle_stade (id_stade, {', '.join(champs)}) VALUES "
                      f"({id_stade}, {', '.join(map(texte, champs.values()))});")
    return "\n".join(lignes + ["COMMIT;", ""])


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
    dates, clim = ex.charger_observations(Stockage(racine / "observations"), ids)

    completes = []
    for code, c in CULTURES.items():
        regles = [r for r in REGLES if r["culture"] == code]
        cal = {"formule": c["formule"], "base": c["t_base"], "plafond": c["t_plafond"], "bornes": bornes(c["stades"])}
        bornes_stade = list(cal["bornes"])
        tests = [(code, f"{r['ordre']}:{r['code']}", bornes_stade[r["ordre"] - 1], bornes_stade[r["ordre"]],
                  r["variable"], r["comparateur"], r["seuil_jour"]) for r in regles]
        r_cult = rendements[rendements["culture"] == code]
        surfaces = r_cult.groupby("code_dept")["surface_ha"].median()
        w = poids[[i for i, d in enumerate(depts) if surfaces.get(d, 0) >= c["surface"]]].sum(axis=0)
        valeurs = {t[1]: [] for t in tests}
        for annee in ex.REFERENCE:
            semis_an = annee - 1 if c["saison"] == "HIVER" else annee
            d0 = pd.Timestamp(semis_an, *c["semis"])
            if d0 < dates[0]:
                continue
            i = dates.get_loc(d0)
            tranche = {v: t[i:i + c["duree_max_cycle"]] for v, t in clim.items()}
            for cle, x in ex.indicateurs(tranche, cal, tests).items():
                valeurs[cle].append(x)
        for r, t in zip(regles, tests):
            x = np.concatenate(valeurs[t[1]])
            ww = np.tile(w, len(valeurs[t[1]]))
            p90 = ex.quantiles_ponderes(x, ww, [0.9])[0]
            evalues = float((ww * ~np.isnan(x)).sum() / ww.sum())
            t = tolerance(p90, r["eliminatoire"])
            if r.get("plafond_risque"):
                t = plafonner_risque(t)
            completes.append({**r, **t, "p90_jours": p90,
                              "part_cycles_evalues": round(evalues, 3)})
        x, ww = durees_survivantes(code, c, [r for r in completes if r["culture"] == code], dates, clim, w)
        p90 = ex.quantiles_ponderes(x, ww, [0.9])[0]
        completes.append({**regle_cycle_long(code, p90), "p90_jours": p90,
                          "part_cycles_evalues": round(float((ww * ~np.isnan(x)).sum() / ww.sum()), 3)})
        if code == "TOURNESOL":
            completes.append({**regle_eau_tournesol(), "p90_jours": None, "part_cycles_evalues": None})
        log.info("%s : %d règles, durée semis-maturité P90 %.0f jours", code, len(regles) + 1, p90)

    sortie = racine / "reference" / "referentiel" / "candidat"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "referentiel_candidat.sql").write_text(sql(completes), encoding="utf-8", newline="\n")
    ecrire_csv(sortie / "regles_candidates.csv",
               [{**r, "agregat": r.get("agregat", "nb_jours"), "sens": r.get("sens", "max_tolere"),
                 "stade": CULTURES[r["culture"]]["stades"][r["ordre"] - 1][0], "source_ref": r["source"][0],
                 "source_url": r["source"][1],
                 **dict(zip(("verifie_par", "date_verif", "source_type"),
                            RELUES.get((r["culture"], r["ordre"], r["code"]), ("", "", "")))),
                 "supposé": CULTURES[r["culture"]]["suppose"]} for r in completes],
               ["culture", "ordre", "stade", "code", "famille", "agregat", "sens", "variable", "comparateur", "seuil_jour",
                "seuil_stade",
                "type_marge", "m_risque", "m_critique", "m_letal", "eliminatoire", "statut_source", "p90_jours",
                "part_cycles_evalues", "source_ref", "source_url", "note", "verifie_par", "date_verif",
                "source_type", "supposé"])
    log.info("%d règles écrites dans %s", len(completes), sortie)


if __name__ == "__main__":
    main()
