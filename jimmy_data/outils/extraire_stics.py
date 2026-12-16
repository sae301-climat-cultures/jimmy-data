"""Extrait des fichiers plante STICS les paramètres par phase (référentiel phénologique, à relire par DATA).

Usage :
  python -m jimmy_data.outils.extraire_stics
Entrées, dans <JIMMY_DATA_DIR>/brut/modeles/ :
  - stics_ble_10.57745_FDPIXY/ : blé tendre d'hiver, onze variétés (Gawinowski et al., INRAE et Arvalis,
    doi:10.57745/FDPIXY, Licence Ouverte 2.0) : wheat_*_plt.xml et all_parameters ;
  - stics_officiel/ : fichiers plante extraits de la distribution officielle JavaSTICS 10.5.0 (identiques, au
    MD5 près, à ceux de SticsRPacks pour corn, rapeseed, proto_sunflower) : prioritaire, source_type = PRIMAIRE ;
  - stics_sticsrpacks/ (repli, et maisopti absent de la distribution) : maïs, colza, tournesol (STICS V10.0), copiés des dépôts publics SticsRPacks, avec
    origine.json (dépôt, commit, adresse). Ce ne sont pas les fichiers de la distribution officielle (qui demande
    une inscription) et leur licence propre n'est pas indiquée : source_type = SECONDAIRE.
Sorties, dans <JIMMY_DATA_DIR>/reference/referentiel/ :
  - stics_seuils_phase.csv : par fichier et par phase, températures de gel (tgel…10 et tgel…90) et option activée
    ou non. Une valeur dont l'option vaut « no » n'est pas utilisée par le modèle ;
  - stics_parametres.csv : paramètres de température du fichier (vide si -999) ;
  - stics_varietes.csv : paramètres de développement par variété.
Chaque ligne porte sa traçabilité (methode_obtention = FICHIER_MODELE) ; verifie_par reste vide : une valeur
n'entre dans la base comme réelle qu'après relecture.
Attention : les cumuls de STICS (stlevamf, stlevdrp…) peuvent être freinés par la vernalisation et la photopériode
(blé, colza) et calculés sur la température dans le couvert (colonne temperature_utilisee) : ils ne sont pas
forcément des degrés-jours simples à recopier dans dj_passage.
"""
import argparse
import hashlib
import io
import json
import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from jimmy_data.export import ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)

BLE = "BLE_TENDRE_HIVER"
SOURCE_BLE = {
    "source_ref": "Gawinowski et al., Varietal parameterization of eleven modern French wheat cultivars in the "
                  "STICS crop model, INRAE et Arvalis",
    "source_url": "https://doi.org/10.57745/FDPIXY",
    "source_type": "PRIMAIRE", "methode_obtention": "FICHIER_MODELE", "verifie_par": "", "date_verif": "",
}
# fichier de stics_sticsrpacks/ → (culture, statut du fichier)
AUTRES = {
    "corn_plt.xml": ("MAIS", "dépôt de tests"),
    "maisopti_plt.xml": ("MAIS", "données d'exemple"),
    "rapeseed_plt.xml": ("COLZA", "dépôt de tests"),
    "proto_sunflower_plt.xml": ("TOURNESOL", "prototype, dépôt de tests"),
}
# distribution officielle (inscription requise sur la forge INRAE) ; MD5 de l'archive lue : voir stics_officiel/
SOURCE_OFFICIEL = "https://stics.inrae.fr/ (JavaSTICS-10.5.0-STICS-10.5.0.zip)"
TRACE = list(SOURCE_BLE) + ["fichier", "empreinte_md5"]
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


def nombre(valeur: str) -> float | str:
    """-999 est le « non renseigné » de STICS : champ vide."""
    return "" if float(valeur) == -999 else float(valeur)


def seuils_phase(params: dict, options: dict, culture: str = BLE) -> list[dict]:
    manquants = [n for _, a, b in GEL.values() for n in (a, b) if n not in params]
    if manquants:
        raise ValueError(f"Paramètres de gel absents : {manquants}")
    return [{"culture": culture, "phase": phase, "option": option, "active": options.get(option, ""),
             "t_gel_10_c": nombre(params[a]), "t_gel_90_c": nombre(params[b]),
             "parametres": f"{a} / {b}"} for phase, (option, a, b) in GEL.items()]


def varietes(lignes: list[tuple]) -> list[dict]:
    """Blé : feuille « Cultivar, Parameter, Value, type » → une ligne par variété × paramètre de développement."""
    sorties = []
    for l in lignes[1:]:
        if l and l[0] and l[1] in VARIETAUX:
            sorties.append({"culture": BLE, "variete": l[0], "parametre": l[1], "valeur": round(float(l[2]), 1),
                            "calibration": l[3] if len(l) > 3 and l[3] else ""})
    return sorties


def varietes_du_fichier(chemin: Path, culture: str) -> list[dict]:
    """Paramètres de développement des variétés décrites dans un fichier plante."""
    return [{"culture": culture, "variete": v.get("nom"), "parametre": p.get("nom"),
             "valeur": nombre(p.text.strip()), "calibration": ""}
            for v in ET.parse(chemin).getroot().iter("variete") for p in v.iter("param")
            if p.get("nom") in VARIETAUX and (p.text or "").strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brut", default=str(DONNEES / "brut" / "modeles"))
    ap.add_argument("--sortie", default=str(DONNEES / "reference" / "referentiel"))
    args = ap.parse_args()
    configurer_logs()
    brut, sortie = Path(args.brut), Path(args.sortie)
    seuils, parametres, par_variete = [], [], []

    def trace(f: Path, source: dict) -> dict:
        return {**source, "fichier": f.name, "empreinte_md5": hashlib.md5(f.read_bytes()).hexdigest()}

    def ajouter(f: Path, culture: str, statut: str, source: dict) -> None:
        params, options = lire_plante(f)
        commun = {"statut_fichier": statut, "temperature_utilisee": options.get("codetemp", ""), **trace(f, source)}
        seuils.extend({**l, **commun} for l in seuils_phase(params, options, culture))
        parametres.extend({"culture": culture, "parametre": n, "valeur": nombre(params[n]), **commun}
                          for n in COMMUNS if n in params)

    # Blé : onze fichiers qui doivent porter les mêmes températures ; variétés dans all_parameters
    ble = brut / "stics_ble_10.57745_FDPIXY"
    fichiers = sorted(f for f in ble.glob("wheat_*_plt.xml") if "Arvalis" not in f.name)
    if not fichiers:
        raise SystemExit(f"Aucun fichier wheat_*_plt.xml dans {ble}")
    lus = {f: lire_plante(f) for f in fichiers}
    reference, (params, options) = next(iter(lus.items()))
    utiles = set(COMMUNS) | {n for _, a, b in GEL.values() for n in (a, b)}
    for f, (p, o) in lus.items():
        differents = [n for n in utiles if p.get(n) != params.get(n)] + [g[0] for g in GEL.values()
                                                                       if o.get(g[0]) != options.get(g[0])]
        if differents:
            raise SystemExit(f"{f.name} diffère de {reference.name} sur {differents} : à examiner avant extraction")
    ajouter(reference, BLE, "jeu publié", SOURCE_BLE)

    import openpyxl                      # all_parameters.tab : version d'origine, un classeur Excel
    table = ble / "all_parameters.tab"
    wb = openpyxl.load_workbook(io.BytesIO(table.read_bytes()), read_only=True)
    lignes = varietes(list(wb.worksheets[0].iter_rows(values_only=True)))
    if not lignes:
        raise SystemExit("Aucun paramètre variétal lu : format de all_parameters inattendu.")
    par_variete.extend({**l, "statut_fichier": "jeu publié", **trace(table, SOURCE_BLE)} for l in lignes)

    # Maïs, colza, tournesol
    autres = brut / "stics_sticsrpacks"
    officiel = brut / "stics_officiel"
    origine = json.loads((autres / "origine.json").read_text(encoding="utf-8")) if autres.exists() else {}
    for nom, (culture, statut) in AUTRES.items():
        f = officiel / nom                      # distribution officielle JavaSTICS 10.5.0 : prioritaire
        if f.exists():
            source = {"source_ref": f"STICS 10.5.0, distribution officielle JavaSTICS-10.5.0-STICS-10.5.0.zip, "
                                    f"plant/{nom}, licence du modèle CeCILL-C v2.1",
                      "source_url": SOURCE_OFFICIEL, "source_type": "PRIMAIRE",
                      "methode_obtention": "FICHIER_MODELE", "verifie_par": "", "date_verif": ""}
        else:
            f = autres / nom
            if not f.exists():
                log.warning("%s absent : %s non extrait de ce fichier", nom, culture)
                continue
            o = origine[nom]
            source = {"source_ref": f"STICS V10.0, {o['chemin']}, dépôt {o['depot']}, commit {o['commit'][:10]}",
                      "source_url": o["url"], "source_type": "SECONDAIRE", "methode_obtention": "FICHIER_MODELE",
                      "verifie_par": "", "date_verif": ""}
        ajouter(f, culture, statut, source)
        par_variete.extend({**l, "statut_fichier": statut, **trace(f, source)}
                           for l in varietes_du_fichier(f, culture))

    commun = ["statut_fichier", "temperature_utilisee", *TRACE]
    ecrire_csv(sortie / "stics_seuils_phase.csv", seuils,
               ["culture", "phase", "option", "active", "t_gel_10_c", "t_gel_90_c", "parametres", *commun])
    ecrire_csv(sortie / "stics_parametres.csv", parametres, ["culture", "parametre", "valeur", *commun])
    ecrire_csv(sortie / "stics_varietes.csv", par_variete,
               ["culture", "variete", "parametre", "valeur", "calibration", "statut_fichier", *TRACE])
    log.info("%s ; %d seuils, %d variétés, écrits dans %s", ", ".join(sorted({l["culture"] for l in seuils})),
             len(seuils), len({(l["culture"], l["variete"], l["fichier"]) for l in par_variete}), sortie)


if __name__ == "__main__":
    main()
