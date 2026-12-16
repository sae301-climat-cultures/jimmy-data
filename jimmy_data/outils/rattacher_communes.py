"""T15 · Rattache chaque commune d'un département à son point de grille, pour une source donnée.

Usage :
  python -m jimmy_data.outils.rattacher_communes --source OPEN_METEO --dept 77
  python -m jimmy_data.outils.rattacher_communes --source NEX_GDDP --dept 77     (après l'import NEX)
  python -m jimmy_data.outils.rattacher_communes --source DRIAS --dept 77        (après l'import DRIAS)
  python -m jimmy_data.outils.rattacher_communes --dept france --paralleles 8 --sortie /data/reference/OPEN_METEO/france
Méthode :
  - OPEN_METEO : un appel d'un jour au centre de chaque commune ; l'API renvoie le point qu'elle utilise
    réellement (1 appel par commune, mis en cache) ;
  - NEX_GDDP, DRIAS : point du catalogue importé le plus proche du centre de la commune.
Sorties (contratInterface §4, E2), dans <JIMMY_DATA_DIR>/reference/<SOURCE>/ :
  point_grille.csv et commune_point.csv.
"""
import argparse
import csv
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from jimmy_data import rattachement
from jimmy_data.adaptateurs.open_meteo import SOURCE as OPEN_METEO, id_point
from jimmy_data.adaptateurs.openmeteo_client import ClientOpenMeteo, QuotaDepasse
from jimmy_data.export import COLONNES_E2_COMMUNES, COLONNES_E2_POINTS, ecrire_csv
from jimmy_data.outils._commun import DONNEES, charger_env, configurer_logs
from jimmy_data.stockage import Stockage

MODELE_REFERENCE = "MRI_AGCM3_2_S"   # grille supposée commune aux modèles Open-Meteo : à vérifier (T14)
SOURCES = ["OPEN_METEO", "NEX_GDDP", "DRIAS", "SAFRAN"]   # SAFRAN : observations, JIMMY_DATA_DIR=…/observations
log = logging.getLogger(__name__)

# Conservé pour les tests et la compatibilité : la fonction vit dans jimmy_data.rattachement
communes_du_departement = rattachement.communes_du_departement


def _open_meteo(communes: list[dict], paralleles: int = 1) -> tuple[pd.DataFrame, list[dict]]:
    client = ClientOpenMeteo.depuis_environnement()

    def point_de(c: dict) -> dict:
        lon_c, lat_c = c["centre"]["coordinates"]
        return client.serie_journaliere(lat_c, lon_c, "2020-01-01", "2020-01-01", MODELE_REFERENCE)

    try:
        with ThreadPoolExecutor(max_workers=max(1, paralleles)) as ex:
            reponses = list(ex.map(point_de, communes))         # même ordre que les communes
    except QuotaDepasse:
        log.error("Quota dépassé : relancer plus tard, le cache reprendra où on s'est arrêté.")
        raise SystemExit(1)
    points, lignes = {}, []
    for c, r in zip(communes, reponses):
        lon_c, lat_c = c["centre"]["coordinates"]
        pid = id_point(r["latitude"], r["longitude"])
        points[pid] = {"id_point": pid, "lat": r["latitude"], "lon": r["longitude"], "altitude_m": r.get("elevation")}
        lignes.append({
            "code_insee": c["code"], "nom": c["nom"], "code_dept": c["codeDepartement"],
            "lat_centre": round(lat_c, 4), "lon_centre": round(lon_c, 4), "source": OPEN_METEO, "id_point": pid,
            "distance_km": round(rattachement.distance_km(lat_c, lon_c, r["latitude"], r["longitude"]), 2),
        })
    return pd.DataFrame(list(points.values())), sorted(lignes, key=lambda l: l["code_insee"])


def communes_d_un_rattachement(chemin: Path) -> list[dict]:
    """Communes et centres d'un commune_point.csv déjà produit, au format de geo.api.gouv.fr."""
    with open(chemin, encoding="utf-8") as f:
        return [{"code": l["code_insee"], "nom": l["nom"], "codeDepartement": l["code_dept"],
                 "centre": {"coordinates": [float(l["lon_centre"]), float(l["lat_centre"])]}}
                for l in csv.DictReader(f, delimiter=";")]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=SOURCES, default="OPEN_METEO")
    ap.add_argument("--dept", nargs="+", default=["77"], help="un ou plusieurs départements, ou « france »")
    ap.add_argument("--paralleles", type=int, default=1, help="appels Open-Meteo simultanés")
    ap.add_argument("--sortie", help="dossier de sortie (défaut : <JIMMY_DATA_DIR>/reference/<SOURCE>)")
    ap.add_argument("--communes", help="commune_point.csv existant : reprend ses communes au lieu d'appeler l'API")
    args = ap.parse_args()
    charger_env(); configurer_logs()

    try:
        depts = rattachement.departements(args.dept)
        if args.communes:                      # liste déjà connue : aucun appel à geo.api.gouv.fr
            communes = [c for c in communes_d_un_rattachement(Path(args.communes)) if c["codeDepartement"] in depts]
        else:
            communes = [c for d in depts for c in communes_du_departement(d) if c.get("centre")]
    except ValueError as e:
        raise SystemExit(str(e))
    if not communes:
        raise SystemExit("Aucune commune pour ces départements.")
    log.info("%d communes dans %s", len(communes), depts[0] if len(depts) == 1 else f"{len(depts)} départements")
    if args.source == OPEN_METEO:
        points, lignes = _open_meteo(communes, args.paralleles)
    else:
        points = Stockage().points(args.source)
        try:
            lignes = rattachement.plus_proches(communes, points, args.source)
        except ValueError as e:
            raise SystemExit(str(e))

    sortie = Path(args.sortie) if args.sortie else DONNEES / "reference" / args.source
    ids = {l["id_point"] for l in lignes}
    ecrire_csv(sortie / "point_grille.csv", rattachement.lignes_points(points, ids, args.source), COLONNES_E2_POINTS)
    ecrire_csv(sortie / "commune_point.csv", lignes, COLONNES_E2_COMMUNES)
    seuil = rattachement.DISTANCE_ALERTE_KM[args.source]
    loin = [l for l in lignes if l["distance_km"] > seuil]
    log.info("%d communes, %d points de grille, %d rattachements à plus de %d km", len(lignes), len(ids), len(loin), seuil)
    for l in loin[:10]:
        log.warning("%s %s : point à %.1f km", l["code_insee"], l["nom"], l["distance_km"])


if __name__ == "__main__":
    main()
