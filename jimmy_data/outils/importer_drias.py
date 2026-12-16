"""Importe des fichiers NetCDF DRIAS-2020, téléchargés depuis le portail DRIAS, dans le stockage Jimmy-Data.

Exemples (dans le conteneur, les fichiers étant placés dans <JIMMY_DATA_DIR>/brut/drias) :
  python -m jimmy_data.outils.importer_drias --zone 77
  python -m jimmy_data.outils.importer_drias /data/brut/drias/tasminAdjust_France_*.nc --modele CNRM-CM5_ALADIN63 --scenario rcp85
Sans fichier en argument, tous les .nc de <JIMMY_DATA_DIR>/brut/drias sont importés.
Ensuite : python -m jimmy_data.outils.bilan --source DRIAS
"""
import argparse
import logging

from jimmy_data.adaptateurs.drias import ErreurDrias, importer
from jimmy_data.outils._commun import DONNEES, ZONES, configurer_logs
from jimmy_data.stockage import Stockage


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fichiers", nargs="*", help="fichiers .nc (défaut : <JIMMY_DATA_DIR>/brut/drias/*.nc)")
    ap.add_argument("--zone", choices=sorted(ZONES), help="découpe (défaut : tout le fichier)")
    ap.add_argument("--modele", help="si absent des attributs et du nom de fichier, ex. CNRM-CM5_ALADIN63")
    ap.add_argument("--scenario", choices=["historical", "rcp26", "rcp45", "rcp85"])
    ap.add_argument("--bloc-annees", type=int, default=5, help="années lues à la fois (mémoire)")
    args = ap.parse_args()
    configurer_logs()

    fichiers = args.fichiers or sorted(str(p) for p in (DONNEES / "brut" / "drias").glob("*.nc"))
    if not fichiers:
        raise SystemExit(f"Aucun fichier .nc dans {DONNEES / 'brut' / 'drias'}")
    try:
        res = importer(Stockage(), fichiers, ZONES.get(args.zone), args.bloc_annees, args.modele, args.scenario)
    except (ErreurDrias, ValueError) as e:
        raise SystemExit(f"Import arrêté : {e}")
    for sim, n in res.items():
        logging.info("%s %s : %d points écrits", sim.modele, sim.scenario, n)


if __name__ == "__main__":
    main()
