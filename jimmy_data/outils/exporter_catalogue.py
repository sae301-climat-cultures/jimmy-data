"""Catalogue des simulations du stockage, pour la table dim_modele et les fiches modèles.

Usage :
  python -m jimmy_data.outils.exporter_catalogue
Sortie : <JIMMY_DATA_DIR>/reference/modeles.csv, une ligne par simulation (source × modèle × scénario).
Les cinq premières colonnes sont celles de dim_modele. date_debut et date_fin sont lues dans la série d'un
point ; couvre_2050 vaut non si elle s'arrête avant le 31/12/2050 (dernier horizon de dim_horizon).
La colonne « retenu » de la base n'est pas produite : le choix des simulations revient à DATA.
"""
import argparse
import logging
from datetime import date
from pathlib import Path

from jimmy_data import catalogue_modeles
from jimmy_data.export import ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs
from jimmy_data.stockage import Stockage

log = logging.getLogger(__name__)

COLONNES = ["source_donnees", "code_api", "scenario", "institut", "resolution_km", "resolution_donnees_km",
            "date_debut", "date_fin", "n_points", "couvre_2050"]
FIN_DERNIER_HORIZON = date(2050, 12, 31)


def lignes(stockage: Stockage) -> list[dict]:
    resultat = []
    for sim in stockage.simulations():
        points = stockage.points_de(sim)
        if not points:
            continue
        dates = stockage.lire_serie(sim, points[0])["date"]
        resultat.append({
            "source_donnees": sim.source, "code_api": sim.modele, "scenario": sim.scenario,
            **catalogue_modeles.fiche(sim.source, sim.modele),
            "date_debut": dates.min(), "date_fin": dates.max(), "n_points": len(points),
            "couvre_2050": "oui" if dates.max() >= FIN_DERNIER_HORIZON else "non",
        })
    return sorted(resultat, key=lambda l: (l["source_donnees"], l["code_api"], l["scenario"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sortie", default=str(DONNEES / "reference" / "modeles.csv"))
    args = ap.parse_args()
    configurer_logs()
    toutes = lignes(Stockage())
    if not toutes:
        raise SystemExit("Aucune simulation dans le stockage.")
    ecrire_csv(Path(args.sortie), toutes, COLONNES)
    log.info("%d simulations écrites dans %s", len(toutes), args.sortie)
    for l in toutes:
        if l["couvre_2050"] == "non":
            log.warning("%s %s %s s'arrête au %s", l["source_donnees"], l["code_api"], l["scenario"], l["date_fin"])


if __name__ == "__main__":
    main()
