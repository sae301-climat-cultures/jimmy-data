"""Retire du stockage les séries des points qui ne servent aucune commune (pays voisins, mer).

La découpe NEX est un rectangle autour de la France : une partie de ses points est à l'étranger.
Seuls les points de point_grille.csv (communes rattachées) sont gardés.

Usage :
  python -m jimmy_data.outils.restreindre_points --source NEX_GDDP --points /data/reference/NEX_GDDP/france/point_grille.csv
      (affiche ce qui serait retiré, sans rien toucher)
  ... --appliquer                     supprime les séries et retire les points du catalogue
  ... --modeles MRI-ESM2-0 CNRM-CM6-1 seulement ces modèles (les autres imports peuvent tourner)
Les fichiers bruts (brut/nex/) ne sont pas touchés : une série retirée peut être réimportée.
Ensuite : python -m jimmy_data.outils.bilan --source NEX_GDDP
"""
import argparse
import csv
import logging

from jimmy_data.outils._commun import configurer_logs
from jimmy_data.stockage import Stockage

log = logging.getLogger(__name__)


def restreindre(stockage: Stockage, source: str, garder: set[str], modeles: list[str] | None,
                appliquer: bool) -> tuple[int, int]:
    """Renvoie (séries retirées, séries gardées)."""
    retirees = gardees = 0
    for sim in stockage.simulations():
        if sim.source != source or (modeles and sim.modele not in modeles):
            continue
        hors = [p for p in stockage.points_de(sim) if p not in garder]
        gardees += len(stockage.points_de(sim)) - len(hors)
        retirees += len(hors)
        if appliquer:
            for pid in hors:
                stockage._chemin_serie(sim, pid).unlink()
        log.info("%s %s : %d séries hors des communes%s", sim.modele, sim.scenario, len(hors),
                 " retirées" if appliquer else "")
    if appliquer and not modeles:                     # catalogue : seulement quand aucun import ne tourne
        points = stockage.points(source)
        stockage.remplacer_points(source, points[points["id_point"].isin(garder)])
    return retirees, gardees


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True)
    ap.add_argument("--points", required=True, help="point_grille.csv des points à garder")
    ap.add_argument("--modeles", nargs="*")
    ap.add_argument("--appliquer", action="store_true")
    args = ap.parse_args()
    configurer_logs()
    with open(args.points, encoding="utf-8") as f:
        garder = {l["id_point"] for l in csv.DictReader(f, delimiter=";")}
    if not garder:
        raise SystemExit("Aucun point à garder : fichier vide, rien n'est retiré.")
    retirees, gardees = restreindre(Stockage(), args.source, garder, args.modeles, args.appliquer)
    log.info("%d séries %s, %d gardées", retirees, "retirées" if args.appliquer else "à retirer (--appliquer)", gardees)


if __name__ == "__main__":
    main()
