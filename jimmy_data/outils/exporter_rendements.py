"""Rendements départementaux Agreste (calibration du score, noteConception §5.4).

Usage :
  python -m jimmy_data.outils.exporter_rendements
Entrée : le classeur départemental de la Statistique agricole annuelle, extrait de l'archive
« séries longues » d'Agreste dans <JIMMY_DATA_DIR>/brut/agreste/ (feuille COP).
Sortie : <JIMMY_DATA_DIR>/reference/rendements/rendements_departement.csv, métropole seulement :
code_dept, annee, culture, surface_ha, rendement_q_ha, production_q, statut_qualite, origine.
Les valeurs d'Agreste sont reprises telles quelles (origine AGRESTE). Seule exception, la ligne MAIS_GRAIN :
le classeur n'a pas de total irrigué + non irrigué, il est calculé ici (origine CALCULE).
Source à citer : « Agreste - Statistique agricole annuelle - SSP / Ministère en charge de l'agriculture ».
"""
import argparse
import logging
from pathlib import Path

from jimmy_data.export import ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.rattachement import DEPARTEMENTS_METROPOLE

log = logging.getLogger(__name__)

CULTURES = {                      # début du libellé LIB_SAA → code
    "01 - ": "BLE_TENDRE_HIVER", "14 - ": "MAIS_GRAIN_IRRIGUE", "15 - ": "MAIS_GRAIN_NON_IRRIGUE",
    "31 - ": "COLZA", "32 - ": "TOURNESOL",
}
MESURES = {"SURF": "surface_ha", "REND": "rendement_q_ha", "PROD": "production_q"}
COLONNES = ["code_dept", "annee", "culture", *MESURES.values(), "statut_qualite", "origine"]


def code_departement(libelle: str) -> str | None:
    """« 077 - Seine-et-Marne » → 77, « 02A - … » → 2A ; None hors métropole."""
    code = libelle.split(" - ")[0].strip().upper()
    code = code[1:] if len(code) == 3 and code.startswith("0") else code
    return code if code in DEPARTEMENTS_METROPOLE else None


def lire(lignes: list[tuple]) -> list[dict]:
    """Lignes de la feuille COP (en-tête LIB_REG2, LIB_DEP, … comprise) → une ligne par dept × année × culture."""
    i = next((i for i, l in enumerate(lignes) if l and "LIB_DEP" in l), None)
    if i is None:
        raise ValueError("En-tête LIB_DEP introuvable : format du classeur inattendu")
    entete = list(lignes[i])
    colonnes = {}                                     # (annee, mesure) → position
    for j, nom in enumerate(entete):
        prefixe, _, annee = str(nom).partition("_")
        if prefixe in MESURES and annee.isdigit():
            colonnes[int(annee), MESURES[prefixe]] = j
    annees = sorted({a for a, _ in colonnes})
    if not annees:
        raise ValueError("Aucune colonne SURF_/REND_/PROD_ : format du classeur inattendu")
    dep, lib, statut = (entete.index(n) for n in ("LIB_DEP", "LIB_SAA", "STATUT_QUALITE"))
    sorties = []
    for l in lignes[i + 1:]:
        if not l or not l[dep] or not l[lib]:
            continue
        code = code_departement(str(l[dep]))
        culture = next((c for p, c in CULTURES.items() if str(l[lib]).startswith(p)), None)
        if code is None or culture is None:
            continue
        for a in annees:
            valeurs = {m: l[colonnes[a, m]] if (a, m) in colonnes else None for m in MESURES.values()}
            if all(v is None for v in valeurs.values()):
                continue
            sorties.append({"code_dept": code, "annee": a, "culture": culture, **valeurs,
                            "statut_qualite": l[statut] or "", "origine": "AGRESTE"})
    return sorties + total_mais(sorties)


def total_mais(lignes: list[dict]) -> list[dict]:
    """Maïs grain = irrigué + non irrigué. Rien n'est calculé si une partie cultivée n'a pas de production."""
    parts: dict[tuple, list[dict]] = {}
    for l in lignes:
        if l["culture"].startswith("MAIS_GRAIN_"):
            parts.setdefault((l["code_dept"], l["annee"]), []).append(l)
    totaux = []
    for (dept, annee), morceaux in sorted(parts.items()):
        cultives = [m for m in morceaux if m["surface_ha"]]
        if not cultives or any(m["production_q"] is None for m in cultives):
            continue
        surface = sum(m["surface_ha"] for m in cultives)
        production = sum(m["production_q"] for m in cultives)
        totaux.append({"code_dept": dept, "annee": annee, "culture": "MAIS_GRAIN", "surface_ha": surface,
                       "rendement_q_ha": round(production / surface, 2), "production_q": production,
                       "statut_qualite": "", "origine": "CALCULE"})
    return totaux


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--classeur", help="défaut : le seul *departementales.xlsx sous brut/agreste/")
    ap.add_argument("--sortie", default=str(DONNEES / "reference" / "rendements" / "rendements_departement.csv"))
    args = ap.parse_args()
    configurer_logs()
    if args.classeur:
        classeur = Path(args.classeur)
    else:
        trouves = sorted((DONNEES / "brut" / "agreste").rglob("*departementales.xlsx"))
        if len(trouves) != 1:
            raise SystemExit(f"{len(trouves)} classeurs départementaux sous brut/agreste/ : préciser --classeur")
        classeur = trouves[0]
    import openpyxl                                   # seul outil qui lit un classeur
    wb = openpyxl.load_workbook(classeur, read_only=True)
    feuille = wb["COP"]
    feuille.reset_dimensions()                        # dimensions mal déclarées dans le fichier d'Agreste
    lignes = lire(list(feuille.iter_rows(values_only=True)))
    if not lignes:
        raise SystemExit("Aucune ligne lue : rien n'est écrit.")
    lignes.sort(key=lambda l: (l["culture"], l["code_dept"], l["annee"]))
    ecrire_csv(args.sortie, lignes, COLONNES)
    log.info("%d lignes, %d départements, %d-%d, écrites dans %s", len(lignes),
             len({l["code_dept"] for l in lignes}), min(l["annee"] for l in lignes),
             max(l["annee"] for l in lignes), args.sortie)


if __name__ == "__main__":
    main()
