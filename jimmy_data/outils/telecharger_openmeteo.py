"""T16 · Télécharge les séries Open-Meteo d'un ensemble de points × modèles.

Usage :
  python -m jimmy_data.outils.telecharger_openmeteo --points P_48.54_2.66 --modeles MRI_AGCM3_2_S FGOALS_f3_H   (échantillon)
  python -m jimmy_data.outils.telecharger_openmeteo                                                             (tout le 77)
  python -m jimmy_data.outils.telecharger_openmeteo --reference /data/reference/OPEN_METEO/france/point_grille.csv       --sortie /data/export/openmeteo_france --sans-csv --paralleles 6                                           (France)
Entrée : <JIMMY_DATA_DIR>/reference/OPEN_METEO/point_grille.csv (produit par rattacher_communes).
Sorties :
  - stockage Parquet (servi par l'API Jimmy-Data, comme les autres sources) ;
  - <JIMMY_DATA_DIR>/export/openmeteo/serie_*.csv (E1) et bilan_completude.csv (E3, sur la réponse brute).
Coût : environ 1 580 appels pondérés par point × modèle. Mesuré le 27/11/2026 avec l'API gratuite : 1 série
par minute, puis arrêt à la limite horaire au bout d'une dizaine de séries. Le cache permet de reprendre :
relancer la même commande chaque heure jusqu'à « 0 appels réseau ».
Avec la clé (27/11/2026) : 623 séries en 29 min, une à la fois. --paralleles N lance N appels à la fois ;
l'écriture dans le stockage reste dans un seul fil. --sans-csv : pas de CSV E1 (~1,4 Mo par série),
le stockage Parquet et l'API suffisent (France : ~60 000 séries).
"""
import argparse
import csv
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jimmy_data.adaptateurs import open_meteo as om
from jimmy_data.adaptateurs.openmeteo_client import (ClientOpenMeteo, ParametreInvalide, QuotaDepasse,
                                                     ReponseInvalide, ServiceIndisponible)
from jimmy_data.export import COLONNES_E1, COLONNES_E3, ecrire_csv
from jimmy_data.outils._commun import DONNEES, charger_env, configurer_logs
from jimmy_data.periodes import HORIZONS
from jimmy_data.stockage import Stockage

log = logging.getLogger(__name__)


def centres_par_point(reference: Path) -> dict[str, list[tuple[float, float]]]:
    """Centres des communes rattachées à chaque point (commune_point.csv voisin), la plus proche d'abord."""
    chemin = reference.with_name("commune_point.csv")
    if not chemin.exists():
        return {}
    with open(chemin, encoding="utf-8") as f:
        lignes = sorted(csv.DictReader(f, delimiter=";"),
                        key=lambda c: (float(c["distance_km"]), c["code_insee"]))
    centres = defaultdict(list)
    for c in lignes:
        centres[c["id_point"]].append((float(c["lat_centre"]), float(c["lon_centre"])))
    return centres


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--points", nargs="*", help="id_point à traiter (défaut : tous)")
    ap.add_argument("--modeles", nargs="*", default=om.MODELES)
    ap.add_argument("--reference", default=str(DONNEES / "reference" / om.SOURCE / "point_grille.csv"))
    ap.add_argument("--sortie", default=str(DONNEES / "export" / "openmeteo"))
    ap.add_argument("--fin", default=om.FIN_SERIE)
    ap.add_argument("--paralleles", type=int, default=1, help="appels simultanés (avec la clé API)")
    ap.add_argument("--sans-csv", action="store_true", help="n'écrit pas les CSV E1, seulement le stockage")
    args = ap.parse_args()
    charger_env(); configurer_logs()

    inconnus = set(args.modeles) - set(om.MODELES)
    if inconnus:
        raise SystemExit(f"Modèles inconnus : {', '.join(sorted(inconnus))}")
    with open(args.reference, encoding="utf-8") as f:
        points = list(csv.DictReader(f, delimiter=";"))
    if args.points:
        points = [p for p in points if p["id_point"] in set(args.points)]
    if not points:
        raise SystemExit("Aucun point à traiter.")

    client, stockage = ClientOpenMeteo.depuis_environnement(), Stockage()
    sortie, bilans = Path(args.sortie), []
    erreurs = (ParametreInvalide, ReponseInvalide, ServiceIndisponible)

    centres = centres_par_point(Path(args.reference))
    manquantes = []

    def recuperer(m: str, p: dict):
        # Redemander les coordonnées d'un point ne renvoie pas toujours ce point (constaté sur 57 des
        # 6 399 points de France) : on essaie alors le centre d'une commune qui lui est rattachée, celui
        # qui l'avait fait apparaître au rattachement. Une réponse d'un autre point n'est jamais gardée.
        candidats = [(float(p["lat_api"]), float(p["lon_api"])), *centres.get(p["id_point"], [])]
        try:
            for lat, lon in candidats:
                r = client.serie_journaliere(lat, lon, om.DEBUT_SERIE, om.fin_serie(m, args.fin), m)
                if om.id_point(r["latitude"], r["longitude"]) == p["id_point"]:
                    return p, r, None
        except erreurs as e:
            return p, None, e
        return p, None, ReponseInvalide(f"aucune des {len(candidats)} coordonnées essayées ne renvoie ce point")

    # Modèle par modèle : avec le quota gratuit (~10 séries par heure), on a d'abord la carte
    # complète d'un modèle, plutôt que les 7 modèles de quelques points.
    # Les points partent par paquets : jamais plus de quelques réponses (plusieurs Mo chacune) en mémoire.
    paquet = max(1, args.paralleles) * 2
    with ThreadPoolExecutor(max_workers=max(1, args.paralleles)) as ex:
        try:
            for m in args.modeles:
                for i in range(0, len(points), paquet):
                    for p, r, e in ex.map(lambda p: recuperer(m, p), points[i:i + paquet]):
                        if e is not None:
                            log.error("%s × %s ignoré : %s", p["id_point"], m, e)
                            manquantes.append((p["id_point"], m))
                            continue
                        if not args.sans_csv:
                            ecrire_csv(sortie / om.nom_fichier_serie(p["id_point"], m), om.lignes_e1(r, m), COLONNES_E1)
                        om.importer_reponse(stockage, r, m)
                        bilans += [om.bilan_completude(r, m, a, b) for a, b in HORIZONS]
                        log.info("%s × %s exporté", p["id_point"], m)
        except QuotaDepasse as e:
            log.error("%s ; arrêt après %d appels réseau : relancer plus tard (reprise par le cache).",
                      e, client.nb_appels_reseau)
    if bilans:
        ecrire_csv(sortie / "bilan_completude.csv", bilans, COLONNES_E3)
    if manquantes:
        log.error("%d séries non obtenues.", len(manquantes))
    log.info("Terminé : %d appels réseau, le reste venait du cache.", client.nb_appels_reseau)


if __name__ == "__main__":
    main()
