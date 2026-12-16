"""Bilan hydrique FAO-56 : valeurs de contrôle des exemples du bulletin."""
import numpy as np
import pytest

from jimmy_data import bilan_hydrique as bh


def test_ra_exemple_8_fao56():
    """FAO-56, exemple 8 : 20° S, 3 septembre (jour 246) : Ra = 32,2 MJ m-2 j-1."""
    ra_mm = bh.rayonnement_extraterrestre(-20.0, np.array([246]))[0]
    assert ra_mm / bh.MJ_EN_MM == pytest.approx(32.2, abs=0.1)


def test_hargreaves_ordre_de_grandeur():
    """Juillet à 48° N, 14-28 °C : ETo de 4 à 6 mm/j ; janvier, 0-6 °C : moins de 1 mm/j."""
    ete = bh.eto_hargreaves(14, 28, 21, bh.rayonnement_extraterrestre(48, np.array([196])))[0]
    hiver = bh.eto_hargreaves(0, 6, 3, bh.rayonnement_extraterrestre(48, np.array([15])))[0]
    assert 4 < ete < 6.5 and hiver < 1


def test_reservoir_se_vide_puis_stresse():
    n = 60
    ks, etr, etm, dep = bh.bilan(np.zeros(n), np.full(n, 5.0), np.full(n, 1.0), ru_mm=100, p=0.5)
    assert (ks[:10] == 1).all()                  # 50 mm facilement utilisables : 10 jours sans stress
    assert ks[11] < 1 and (np.diff(ks[10:]) <= 0).all()
    assert dep.max() <= 100 and (etr <= etm).all()


def test_pluie_remplit_sans_depasser():
    ks, _, _, dep = bh.bilan(np.array([0, 0, 200.0]), np.full(3, 5.0), np.ones(3), ru_mm=100, p=0.5,
                             depletion_initiale=80)
    assert dep[-1] == 0 and ks[0] < 1


def test_jour_manquant_ne_change_rien():
    ks, _, _, dep = bh.bilan(np.array([0, np.nan, 0]), np.full(3, 5.0), np.ones(3), ru_mm=100, p=0.5)
    assert np.isnan(ks[1]) and dep[1] == dep[0] and dep[2] == 10
