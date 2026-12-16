"""Importe des simulations NEX-GDDP-CMIP6 dans le stockage Jimmy-Data.

Exemples (dans le conteneur, voir docker-compose.yml) :
  python -m jimmy_data.outils.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77
  python -m jimmy_data.outils.telecharger_nex --modeles MRI-ESM2-0 CNRM-CM6-1 --scenarios ssp245 ssp585 --debut 1990 --fin 2100 --paralleles 6
  python -m jimmy_data.outils.telecharger_nex --modeles ACCESS-CM2 --points /data/reference/NEX_GDDP/france/point_grille.csv
Reprenable : les découpes déjà téléchargées sont gardées dans <JIMMY_DATA_DIR>/brut/nex.
Ensuite : python -m jimmy_data.outils.bilan --source NEX_GDDP
"""
import argparse
import csv
import logging

from jimmy_data.adaptateurs.nex_gddp import ClientNex, ErreurNex, importer
from jimmy_data.outils._commun import DONNEES, ZONES, configurer_logs
from jimmy_data.stockage import Stockage


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modeles", nargs="+", required=True, help="codes NEX, ex. MRI-ESM2-0")
    ap.add_argument("--scenarios", nargs="+", default=["ssp245", "ssp585"], choices=["ssp245", "ssp585"])
    ap.add_argument("--debut", type=int, default=1990)
    ap.add_argument("--fin", type=int, default=2100)
    ap.add_argument("--zone", choices=sorted(ZONES), default="france")
    ap.add_argument("--paralleles", type=int, default=4,
                    help="découpes téléchargées en même temps (le serveur NASA est lent à répondre, pas à envoyer)")
    ap.add_argument("--points", help="point_grille.csv (E2) : seuls ces points sont écrits, ex. ceux des communes françaises")
    args = ap.parse_args()
    configurer_logs()
    if not (1950 <= args.debut <= args.fin <= 2100):
        raise SystemExit("Années attendues entre 1950 et 2100.")

    garder = None
    if args.points:
        with open(args.points, encoding="utf-8") as f:
            garder = {l["id_point"] for l in csv.DictReader(f, delimiter=";")}
        logging.info("%d points gardés (%s)", len(garder), args.points)
    stockage = Stockage()
    client = ClientNex(DONNEES / "brut" / "nex")
    for modele in args.modeles:
        for scenario in args.scenarios:
            try:
                n = importer(stockage, client, modele, scenario, args.debut, args.fin, ZONES[args.zone],
                             paralleles=args.paralleles, garder=garder)
                logging.info("%s %s : %d points écrits", modele, scenario, n)
            except ErreurNex as e:
                logging.error("%s %s ignoré : %s", modele, scenario, e)


if __name__ == "__main__":
    main()
