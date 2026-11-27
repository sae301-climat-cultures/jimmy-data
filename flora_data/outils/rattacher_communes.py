"""T15 · Rattache chaque commune d'un département au point de grille Open-Meteo qui la couvre.

Usage : python -m flora_data.outils.rattacher_communes --dept 77 [--sortie <FLORA_DATA_DIR>/reference]
Méthode : pour le centre de chaque commune, un appel d'un jour à l'API renvoie les coordonnées
du point de grille réellement utilisé. Coût : 1 appel par commune, mis en cache.
Sorties : point_grille.csv et commune_point.csv (contratInterface §4).
"""
import argparse
import logging
import math
from pathlib import Path

import requests

from flora_data.export_series import ecrire_csv, id_point
from flora_data.adaptateurs.openmeteo_client import ClientOpenMeteo, QuotaDepasse
from flora_data.outils._commun import DONNEES, charger_env, configurer_logs

URL_COMMUNES = "https://geo.api.gouv.fr/departements/{dept}/communes"
MODELE_REFERENCE = "MRI_AGCM3_2_S"   # grille supposée commune aux modèles : à vérifier (T14)
log = logging.getLogger(__name__)


def distance_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def communes_du_departement(dept: str) -> list[dict]:
    if not dept.isalnum() or len(dept) > 3:
        raise ValueError(f"Code département invalide : {dept}")
    r = requests.get(URL_COMMUNES.format(dept=dept),
                     params={"fields": "nom,code,centre,codeDepartement", "format": "json"}, timeout=30)
    r.raise_for_status()
    return r.json()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dept", default="77")
    ap.add_argument("--sortie", default=str(DONNEES / "reference"))
    args = ap.parse_args()
    charger_env(); configurer_logs()

    client = ClientOpenMeteo.depuis_environnement()
    communes = communes_du_departement(args.dept)
    log.info("%d communes dans le %s", len(communes), args.dept)

    points, rattachements = {}, []
    for c in communes:
        lon_c, lat_c = c["centre"]["coordinates"]
        try:
            r = client.serie_journaliere(lat_c, lon_c, "2020-01-01", "2020-01-01", MODELE_REFERENCE)
        except QuotaDepasse:
            log.error("Quota dépassé : relancer plus tard, le cache reprendra où on s'est arrêté.")
            raise SystemExit(1)
        pid = id_point(r["latitude"], r["longitude"])
        points[pid] = {"id_point": pid, "lat_api": r["latitude"], "lon_api": r["longitude"],
                       "altitude_m": r.get("elevation", "")}
        rattachements.append({
            "code_insee": c["code"], "nom": c["nom"], "code_dept": c["codeDepartement"],
            "lat_centre": round(lat_c, 4), "lon_centre": round(lon_c, 4), "id_point": pid,
            "distance_km": round(distance_km(lat_c, lon_c, r["latitude"], r["longitude"]), 2),
        })

    sortie = Path(args.sortie)
    ecrire_csv(sortie / "point_grille.csv", sorted(points.values(), key=lambda p: p["id_point"]),
               ["id_point", "lat_api", "lon_api", "altitude_m"])
    ecrire_csv(sortie / "commune_point.csv", sorted(rattachements, key=lambda c: c["code_insee"]),
               ["code_insee", "nom", "code_dept", "lat_centre", "lon_centre", "id_point", "distance_km"])
    loin = [c for c in rattachements if c["distance_km"] > 7]
    log.info("%d communes, %d points de grille, %d rattachements à plus de 7 km",
             len(rattachements), len(points), len(loin))


if __name__ == "__main__":
    main()
