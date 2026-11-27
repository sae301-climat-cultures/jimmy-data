"""T16 · Télécharge les séries d'un ensemble de points × modèles et les exporte au format E1 et E3.

Usage :
  python -m flora_data.outils.telecharger_series --points P_48.54_2.66 --modeles MRI_AGCM3_2_S FGOALS_f3_H   (échantillon)
  python -m flora_data.outils.telecharger_series                                                             (tout le 77)
Entrée : <FLORA_DATA_DIR>/reference/point_grille.csv (produit par rattacher_communes).
Sorties : <FLORA_DATA_DIR>/export/openmeteo/serie_*.csv et bilan_completude.csv (ignorés par Git).
Coût : ≈ 1 580 appels pondérés par point × modèle ; le cache permet de reprendre après un arrêt.
"""
import argparse
import csv
import logging
from pathlib import Path

from flora_data.export_series import (COLONNES_E1, COLONNES_E3, bilan_completude, ecrire_csv,
                                        lignes_e1, nom_fichier_serie)
from flora_data.adaptateurs.openmeteo_client import (ClientOpenMeteo, ParametreInvalide, QuotaDepasse,
                                           ReponseInvalide, ServiceIndisponible)
from flora_data.outils._commun import DONNEES, DEBUT_SERIE, FIN_SERIE, MODELES, PERIODES, charger_env, configurer_logs

log = logging.getLogger(__name__)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--points", nargs="*", help="id_point à traiter (défaut : tous)")
    ap.add_argument("--modeles", nargs="*", default=MODELES)
    ap.add_argument("--reference", default=str(DONNEES / "reference" / "point_grille.csv"))
    ap.add_argument("--sortie", default=str(DONNEES / "export" / "openmeteo"))
    ap.add_argument("--fin", default=FIN_SERIE)
    args = ap.parse_args()
    charger_env(); configurer_logs()

    inconnus = set(args.modeles) - set(MODELES)
    if inconnus:
        raise SystemExit(f"Modèles inconnus : {', '.join(sorted(inconnus))}")
    with open(args.reference, encoding="utf-8") as f:
        points = list(csv.DictReader(f, delimiter=";"))
    if args.points:
        points = [p for p in points if p["id_point"] in set(args.points)]
    if not points:
        raise SystemExit("Aucun point à traiter.")

    client = ClientOpenMeteo.depuis_environnement()
    sortie, bilans = Path(args.sortie), []
    for p in points:
        for m in args.modeles:
            try:
                r = client.serie_journaliere(float(p["lat_api"]), float(p["lon_api"]), DEBUT_SERIE, args.fin, m)
            except QuotaDepasse:
                log.error("Quota dépassé après %d appels réseau : relancer plus tard (reprise par le cache).",
                          client.nb_appels_reseau)
                break
            except (ParametreInvalide, ReponseInvalide, ServiceIndisponible) as e:
                log.error("%s × %s ignoré : %s", p["id_point"], m, e)
                continue
            ecrire_csv(sortie / nom_fichier_serie(p["id_point"], m), lignes_e1(r, m), COLONNES_E1)
            bilans += [bilan_completude(r, m, a, b) for a, b in PERIODES]
            log.info("%s × %s exporté", p["id_point"], m)
        else:
            continue
        break
    if bilans:
        ecrire_csv(sortie / "bilan_completude.csv", bilans, COLONNES_E3)
    log.info("Terminé : %d appels réseau, le reste venait du cache.", client.nb_appels_reseau)


if __name__ == "__main__":
    main()
