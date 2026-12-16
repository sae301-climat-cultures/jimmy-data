"""Journée exactement au seuil (décision du 11/12/2026, contrat v2.2) : le gel est inclusif.

Un jour gèle si t_min <= seuil_jour (comparateur `<=` de regle_stade). Une journée à -2,0 °C pour un seuil
de -2 °C compte. Les valeurs sont comparées en millièmes entiers : un -2,0 issu d'un calcul flottant
(-1,9999999) compte aussi, et une valeur manquante ne compte jamais.
"""
from datetime import date

import numpy as np

from jimmy_data import moteur


def _regle(comparateur, seuil):
    return moteur.Regle(code="GEL", stade=1, famille="FROID", variable="t_min", comparateur=comparateur,
                        seuil_jour=seuil, agregat="nb_jours", seuil_stade=1, sens="max_tolere", eliminatoire=False)


def _serie(t_min):
    n = len(t_min)
    return moteur.serie_contigue(date(2045, 3, 1), t_min, [10.0] * n, [5.0] * n, [0.0] * n)


def test_gel_inclusif_au_seuil():
    #            pile    au-dessus  en dessous  bruit flottant         manquant
    t_min = [-2.0, -1.999, -2.001, -0.2 * 10 + 1e-9, np.nan]
    jours = moteur._test_jour(_serie(t_min), _regle("<=", -2.0))
    assert jours.tolist() == [True, False, True, True, False]


def test_comparateur_strict_exclut_la_journee_au_seuil():
    # Pour mémoire : avec `<`, la même journée ne compterait pas. Le référentiel utilise `<=` pour le gel.
    jours = moteur._test_jour(_serie([-2.0, -2.001]), _regle("<", -2.0))
    assert jours.tolist() == [False, True]


def test_annee_sans_gel():
    jours = moteur._test_jour(_serie([3.0] * 30), _regle("<=", -2.0))
    assert not jours.any()


def test_referentiel_candidat_gel_toujours_inclusif():
    from jimmy_data.outils.preparer_referentiel import REGLES
    gel = [r for r in REGLES if r["famille"] == "FROID"]
    assert gel and all(r["comparateur"] == "<=" for r in gel), [(r["code"], r["comparateur"]) for r in gel]
