"""Extrait des fichiers plante STICS les paramètres par phase (référentiel phénologique, à relire par DATA).

Usage :
  python -m flora_data.outils.extraire_stics
Entrées, dans <FLORA_DATA_DIR>/brut/modeles/stics_ble_10.57745_FDPIXY/ : les wheat_*_plt.xml et all_parameters
du jeu « Varietal parameterization of eleven modern French wheat cultivars in the STICS crop model »
(Gawinowski et al., INRAE et Arvalis, doi:10.57745/FDPIXY, Licence Ouverte 2.0).
Sorties, dans <FLORA_DATA_DIR>/reference/referentiel/ :
  - stics_ble_seuils_phase.csv : par phase, températures de gel (paramètres tgel…10 et tgel…90) et option activée ;
  - stics_ble_varietes.csv : paramètres de développement calibrés pour chacune des onze variétés ;
  - stics_ble_parametres.csv : paramètres de température communs aux onze fichiers.
Chaque ligne porte sa traçabilité (methode_obtention = FICHIER_MODELE) ; verifie_par reste vide : une valeur
n'entre dans la base comme réelle qu'après relecture.
Attention : les cumuls de STICS (stlevamf, stlevdrp…) sont freinés par la vernalisation et la photopériode.
Ils ne sont PAS des degrés-jours simples et ne peuvent pas être recopiés dans dj_passage.
"""
import argparse
import csv
import hashlib
import io
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from flora_data.export import ecrire_csv
from flora_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)

CULTURE = "BLE_TENDRE_HIVER"
SOURCE = {
    "source_ref": "Gawinowski et al., Varietal parameterization of eleven modern French wheat cultivars in the "
                  "STICS crop model, INRAE et Arvalis",
    "source_url": "https://doi.org/10.57745/FDPIXY",
    "source_type": "PRIMAIRE", "methode_obtention": "FICHIER_MODELE", "verifie_par": "", "date_verif": "",
}
TRACE = list(SOURCE) + ["fichier", "empreinte_md5"]
# phase → (option du fichier, paramètre à 10 %, paramètre à 90 %)
GEL = {
    "LEVEE": ("codgellev", "tgellev10", "tgellev90"),
    "JUVENILE": ("codgeljuv", "tgeljuv10", "tgeljuv90"),
    "ADULTE": ("codgelveg", "tgelveg10", "tgelveg90"),
    "FLORAISON_ET_APRES": ("codgelflo", "tgelflo10", "tgelflo90"),
}
COMMUNS = ["tdmin", "tdmax", "tcmin", "tcmax", "tcxstop", "teopt", "teoptbis", "temin", "temax", "tdebgel",
           "tletale", "tminremp", "tmaxremp", "tfroid", "julvernal", "jvcmini", "stpltger"]
VARIETAUX = ["stlevamf", "stamflax", "stlevdrp", "stdrpmat", "jvc"]


def lire_plante(chemin: Path) -> tuple[dict[str, str], dict[str, str]]:
    """(paramètres de température, {option: libellé du choix retenu}).

    Les seuils à 10 % sont répétés pour chaque variété du fichier : un paramètre extrait dont les valeurs
    diffèrent d'un endroit à l'autre est refusé plutôt que choisi au hasard."""
    racine = ET.parse(chemin).getroot()
    valeurs: dict[str, set] = {}
    for p in racine.iter("param"):
        if p.get("nom") and (p.text or "").strip():
            valeurs.setdefault(p.get("nom"), set()).add(p.text.strip())
    utiles = set(COMMUNS) | {n for _, a, b in GEL.values() for n in (a, b)}
    ambigus = {n: v for n, v in valeurs.items() if n in utiles and len({float(x) for x in v}) > 1}
    if ambigus:
        raise ValueError(f"{chemin.name} : valeurs contradictoires {ambigus}")
    options = {}
    for o in racine.iter("option"):
        choisi = next((c for c in o.findall("choix") if c.get("code") == o.get("choix")), None)
        if choisi is not None:
            options[o.get("nomParam")] = choisi.get("nom")
    return {n: sorted(v)[0] for n, v in valeurs.items()}, options


def seuils_phase(params: dict, options: dict) -> list[dict]:
    manquants = [n for _, a, b in GEL.values() for n in (a, b) if n not in params]
    if manquants:
        raise ValueError(f"Paramètres de gel absents : {manquants}")
    return [{"culture": CULTURE, "phase": phase, "option": option, "active": options.get(option, ""),
             "t_gel_10_c": float(params[a]), "t_gel_90_c": float(params[b]),
             "parametres": f"{a} / {b}"} for phase, (option, a, b) in GEL.items()]


def varietes(lignes: list[tuple]) -> list[dict]:
    """Feuille « Cultivar, Parameter, Value, type » → une ligne par variété × paramètre de développement."""
    sorties = []
    for l in lignes[1:]:
        if l and l[0] and l[1] in VARIETAUX:
            sorties.append({"culture": CULTURE, "variete": l[0], "parametre": l[1], "valeur": round(float(l[2]), 1),
                            "calibration": l[3] if len(l) > 3 and l[3] else ""})
    return sorties


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brut", default=str(DONNEES / "brut" / "modeles" / "stics_ble_10.57745_FDPIXY"))
    ap.add_argument("--sortie", default=str(DONNEES / "reference" / "referentiel"))
    args = ap.parse_args()
    configurer_logs()
    brut, sortie = Path(args.brut), Path(args.sortie)

    fichiers = sorted(f for f in brut.glob("wheat_*_plt.xml") if "Arvalis" not in f.name)
    if not fichiers:
        raise SystemExit(f"Aucun fichier wheat_*_plt.xml dans {brut}")
    lus = {f: lire_plante(f) for f in fichiers}
    reference, (params, options) = next(iter(lus.items()))
    utiles = set(COMMUNS) | {n for _, a, b in GEL.values() for n in (a, b)}
    for f, (p, o) in lus.items():
        differents = [n for n in utiles if p.get(n) != params.get(n)] + [g[0] for g in GEL.values()
                                                                       if o.get(g[0]) != options.get(g[0])]
        if differents:
            raise SystemExit(f"{f.name} diffère de {reference.name} sur {differents} : à examiner avant extraction")

    def trace(f: Path) -> dict:
        return {**SOURCE, "fichier": f.name, "empreinte_md5": hashlib.md5(f.read_bytes()).hexdigest()}

    t = trace(reference)
    ecrire_csv(sortie / "stics_ble_seuils_phase.csv", [{**l, **t} for l in seuils_phase(params, options)],
               ["culture", "phase", "option", "active", "t_gel_10_c", "t_gel_90_c", "parametres", *TRACE])
    ecrire_csv(sortie / "stics_ble_parametres.csv",
               [{"culture": CULTURE, "parametre": n, "valeur": float(params[n]), **t} for n in COMMUNS if n in params],
               ["culture", "parametre", "valeur", *TRACE])

    import openpyxl                      # all_parameters.tab : version d'origine, un classeur Excel
    table = brut / "all_parameters.tab"
    wb = openpyxl.load_workbook(io.BytesIO(table.read_bytes()), read_only=True)
    lignes = varietes(list(wb.worksheets[0].iter_rows(values_only=True)))
    if not lignes:
        raise SystemExit("Aucun paramètre variétal lu : format de all_parameters inattendu.")
    ecrire_csv(sortie / "stics_ble_varietes.csv", [{**l, **trace(table)} for l in lignes],
               ["culture", "variete", "parametre", "valeur", "calibration", *TRACE])
    log.info("%d fichiers lus ; %d phases, %d variétés, écrits dans %s", len(fichiers), len(GEL),
             len({l["variete"] for l in lignes}), sortie)


if __name__ == "__main__":
    main()
