"""Importe des simulations NEX-GDDP-CMIP6 dans le stockage FLORA-Data.

Exemples (dans le conteneur, voir docker-compose.yml) :
  python -m flora_data.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77
  python -m flora_data.telecharger_nex --modeles MRI-ESM2-0 CNRM-CM6-1 --scenarios ssp245 ssp585 --debut 1990 --fin 2100
Reprenable : les découpes déjà téléchargées sont gardées dans <FLORA_DATA_DIR>/brut/nex.
"""
import argparse
import logging
import os
from pathlib import Path

from flora_data.adaptateurs.nex_gddp import FRANCE, ClientNex, ErreurNex, importer
from flora_data.stockage import Stockage

ZONES = {
    "france": FRANCE,
    "77": {"sud": 48.1, "nord": 49.2, "ouest": 2.35, "est": 3.6},   # Seine-et-Marne, pour un premier essai
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modeles", nargs="+", required=True, help="codes NEX, ex. MRI-ESM2-0")
    ap.add_argument("--scenarios", nargs="+", default=["ssp245", "ssp585"], choices=["ssp245", "ssp585"])
    ap.add_argument("--debut", type=int, default=1990)
    ap.add_argument("--fin", type=int, default=2100)
    ap.add_argument("--zone", choices=sorted(ZONES), default="france")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not (1950 <= args.debut <= args.fin <= 2100):
        raise SystemExit("Années attendues entre 1950 et 2100.")

    stockage = Stockage()
    client = ClientNex(Path(os.environ.get("FLORA_DATA_DIR", "data")) / "brut" / "nex")
    for modele in args.modeles:
        for scenario in args.scenarios:
            try:
                n = importer(stockage, client, modele, scenario, args.debut, args.fin, ZONES[args.zone])
                logging.info("%s %s : %d points écrits", modele, scenario, n)
            except ErreurNex as e:
                logging.error("%s %s ignoré : %s", modele, scenario, e)


if __name__ == "__main__":
    main()
