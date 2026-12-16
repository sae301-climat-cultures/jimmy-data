"""Contours des communes (carte de l'application), un fichier GeoJSON par département.

Usage :
  python -m jimmy_data.outils.exporter_contours                       contours simplifiés à 100 m
  python -m jimmy_data.outils.exporter_contours --niveau 50m
Source : jeu « contours-administratifs » de data.gouv.fr (IGN Admin Express pour la métropole), licence ODbL.
Entrée : une référence E2 (commune_point.csv), qui fixe la liste des communes attendues.
Sorties :
  - <JIMMY_DATA_DIR>/brut/contours/communes-<niveau>-<millésime>.geojson.gz  (téléchargé une fois) ;
  - <JIMMY_DATA_DIR>/reference/contours/communes_<dept>.geojson  (propriétés code_insee, nom, code_dept) ;
  - <JIMMY_DATA_DIR>/reference/contours/source.json  (origine, licence, communes sans contour).
Code de sortie 1 s'il manque le contour d'une commune de la référence.
"""
import argparse
import csv
import gzip
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

from jimmy_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)

URL = "https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/{millesime}/geojson/communes-{niveau}.geojson.gz"
NIVEAUX = ["5m", "50m", "100m", "1000m"]
MILLESIME = "2026"
PAGE = "https://www.data.gouv.fr/datasets/contours-administratifs/"


def telecharger(url: str, chemin: Path) -> None:
    """Écriture atomique ; un fichier qui n'est pas un gzip (page d'erreur) n'est pas gardé."""
    r = requests.get(url, timeout=300)
    r.raise_for_status()
    if r.content[:2] != b"\x1f\x8b":
        raise ValueError(f"Réponse inattendue (pas un fichier gzip) : {url}")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    tmp.write_bytes(r.content)
    os.replace(tmp, chemin)


def par_departement(contours: dict, communes: dict[str, dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """Garde les communes de la référence ; renvoie ({dept: features}, codes sans contour)."""
    sorties, trouvees = defaultdict(list), set()
    for f in contours["features"]:
        c = communes.get(f["properties"]["code"])
        geometrie = f.get("geometry")
        if c is None or not geometrie or geometrie.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        trouvees.add(c["code_insee"])
        sorties[c["code_dept"]].append({
            "type": "Feature",
            "properties": {k: c[k] for k in ("code_insee", "nom", "code_dept")},
            "geometry": geometrie,
        })
    for features in sorties.values():
        features.sort(key=lambda f: f["properties"]["code_insee"])
    return dict(sorties), sorted(set(communes) - trouvees)


def _ecrire_json(chemin: Path, objet: dict) -> None:
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(objet, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, chemin)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--niveau", choices=NIVEAUX, default="100m", help="précision de la simplification")
    ap.add_argument("--millesime", default=MILLESIME)
    ap.add_argument("--reference", default=str(DONNEES / "reference" / "NEX_GDDP" / "france" / "commune_point.csv"))
    ap.add_argument("--sortie", default=str(DONNEES / "reference" / "contours"))
    args = ap.parse_args()
    configurer_logs()
    if not args.millesime.isdigit():
        raise SystemExit("Millésime attendu : une année.")

    with open(args.reference, encoding="utf-8") as f:
        communes = {c["code_insee"]: c for c in csv.DictReader(f, delimiter=";")}
    if not communes:
        raise SystemExit("Référence vide.")
    url = URL.format(millesime=args.millesime, niveau=args.niveau)
    brut = DONNEES / "brut" / "contours" / f"communes-{args.niveau}-{args.millesime}.geojson.gz"
    if not brut.exists():
        log.info("Téléchargement de %s", url)
        telecharger(url, brut)
    with gzip.open(brut, "rt", encoding="utf-8") as f:
        sorties, manquantes = par_departement(json.load(f), communes)

    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    for dept, features in sorties.items():
        if not dept.isalnum():
            raise SystemExit(f"Code département invalide dans la référence : {dept}")
        _ecrire_json(sortie / f"communes_{dept}.geojson", {"type": "FeatureCollection", "features": features})
    n = sum(len(f) for f in sorties.values())
    _ecrire_json(sortie / "source.json", {
        "jeu": "contours-administratifs (data.gouv.fr)", "page": PAGE, "url": url,
        "origine": "IGN Admin Express (métropole)", "licence": "ODbL",
        "millesime": args.millesime, "simplification": args.niveau,
        "date_export": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "departements": len(sorties), "communes": n, "communes_sans_contour": manquantes,
    })
    log.info("%d communes, %d départements écrits dans %s", n, len(sorties), sortie)
    if manquantes:
        log.error("%d communes sans contour, dont %s", len(manquantes), ", ".join(manquantes[:5]))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
