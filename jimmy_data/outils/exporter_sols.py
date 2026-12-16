"""Réserve utile en eau des sols, moyenne par commune et par point de grille (bilan hydrique, T31).

Usage :
  python -m jimmy_data.outils.exporter_sols      (après exporter_contours et le rattachement France)
Entrées :
  - <JIMMY_DATA_DIR>/brut/sol/AWCr_mm_0_200.tif et .sd.tif : « Réservoir utile des sols de la France
    métropolitaine », Román Dobarco et al., doi:10.15454/9IRARJ, Licence Ouverte 2.0 (grille de 90 m, mm) ;
  - reference/contours/communes_<dept>.geojson et reference/<SOURCE>/france/commune_point.csv.
Sorties, dans <JIMMY_DATA_DIR>/reference/sol/ :
  - reserve_utile_commune.csv : moyenne des pixels de la commune. part_couverte = part des pixels qui ont une
    valeur ; incertitude_mm = moyenne des écarts-types par pixel (pas l'écart-type de la moyenne), vide hors
    de l'emprise de ce second fichier ;
  - reserve_utile_point_<SOURCE>.csv : moyenne des communes du point, pondérée par leurs pixels valides.
Limite : la moyenne porte sur tous les sols cartographiés, pas sur les seuls sols agricoles que demande la
note de conception (§9.2) : il faudrait une carte d'occupation des sols.
"""
import argparse
import csv
import json
import logging
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.warp import transform_geom

from jimmy_data.export import ecrire_csv
from jimmy_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)

COLONNES_COMMUNE = ["code_insee", "nom", "code_dept", "ru_mm", "incertitude_mm", "part_couverte", "n_pixels"]
COLONNES_POINT = ["id_point", "source", "ru_mm", "n_communes", "n_pixels"]
SOURCES = ["OPEN_METEO", "NEX_GDDP", "DRIAS", "SAFRAN"]


def moyennes_par_zone(chemin: Path, geometries: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pour chaque géométrie (WGS84) : somme des pixels valides, nombre de pixels valides, nombre de pixels.

    Un pixel appartient à la zone qui contient son centre. Une zone plus petite qu'un pixel prend tous
    les pixels qu'elle touche.
    """
    with rasterio.open(chemin) as r:
        projetees = transform_geom("EPSG:4326", r.crs, geometries)
        bande = r.read(1, masked=True, out_dtype="float32")
        transform, forme = r.transform, r.shape
    valeurs = bande.filled(np.nan)
    del bande
    valeurs[~np.isfinite(valeurs) | (valeurs < 0)] = np.nan
    zones = rasterize(((g, i + 1) for i, g in enumerate(projetees)), out_shape=forme, transform=transform,
                      fill=0, dtype="int32")
    n = len(geometries) + 1
    ok = ~np.isnan(valeurs)
    total = np.bincount(zones.ravel(), minlength=n)[1:]
    valides = np.bincount(zones[ok], minlength=n)[1:]
    somme = np.bincount(zones[ok], weights=valeurs[ok], minlength=n)[1:]
    for i in np.flatnonzero(total == 0):
        masque = rasterize([(projetees[i], 1)], out_shape=forme, transform=transform, fill=0, dtype="uint8",
                           all_touched=True).astype(bool)
        total[i], valides[i] = masque.sum(), (masque & ok).sum()
        somme[i] = valeurs[masque & ok].sum()
    return somme, valides, total


def par_point(communes: dict[str, dict], rattachement: list[dict], source: str) -> list[dict]:
    """Moyenne pondérée des communes d'un point ; vide si aucune n'a de valeur."""
    cumul: dict[str, list] = {}
    for l in rattachement:
        c = cumul.setdefault(l["id_point"], [0.0, 0, 0])
        commune = communes[l["code_insee"]]
        if commune["ru_mm"] != "":
            poids = commune["n_pixels"]
            c[0] += commune["ru_mm"] * poids
            c[1] += poids
            c[2] += 1
    return [{"id_point": p, "source": source, "ru_mm": round(s / n, 1) if n else "", "n_communes": k, "n_pixels": n}
            for p, (s, n, k) in sorted(cumul.items())]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brut", default=str(DONNEES / "brut" / "sol"))
    ap.add_argument("--reference", default=str(DONNEES / "reference"))
    args = ap.parse_args()
    configurer_logs()
    brut, reference = Path(args.brut), Path(args.reference)

    features = []
    for f in sorted((reference / "contours").glob("communes_*.geojson")):
        features += json.loads(f.read_text(encoding="utf-8"))["features"]
    if not features:
        raise SystemExit("Aucun contour : lancer d'abord exporter_contours.")
    geometries = [f["geometry"] for f in features]
    log.info("%d communes ; lecture de la réserve utile", len(features))
    somme, valides, total = moyennes_par_zone(brut / "AWCr_mm_0_200.tif", geometries)
    log.info("Lecture de l'incertitude")
    somme_sd, valides_sd, _ = moyennes_par_zone(brut / "AWCr_mm_0_200.sd.tif", geometries)

    communes = {}
    for i, f in enumerate(features):
        v = int(valides[i])
        communes[f["properties"]["code_insee"]] = {
            **f["properties"],
            "ru_mm": round(float(somme[i]) / v, 1) if v else "",
            "incertitude_mm": round(float(somme_sd[i]) / int(valides_sd[i]), 1) if valides_sd[i] else "",
            "part_couverte": round(v / int(total[i]), 3) if total[i] else 0.0,
            "n_pixels": v,
        }
    sortie = reference / "sol"
    ecrire_csv(sortie / "reserve_utile_commune.csv", [communes[c] for c in sorted(communes)], COLONNES_COMMUNE)
    sans = [c for c, l in communes.items() if l["ru_mm"] == ""]
    log.info("%d communes écrites, %d sans valeur, %d sans incertitude", len(communes), len(sans),
             sum(l["incertitude_mm"] == "" for l in communes.values()))
    for source in SOURCES:
        chemin = reference / source / "france" / "commune_point.csv"
        if not chemin.exists():
            continue
        with open(chemin, encoding="utf-8") as f:
            lignes = par_point(communes, list(csv.DictReader(f, delimiter=";")), source)
        ecrire_csv(sortie / f"reserve_utile_point_{source}.csv", lignes, COLONNES_POINT)
        log.info("%s : %d points, %d sans valeur", source, len(lignes), sum(l["ru_mm"] == "" for l in lignes))


if __name__ == "__main__":
    main()
