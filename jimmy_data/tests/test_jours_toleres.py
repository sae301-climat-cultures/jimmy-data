"""Exploration des jours de stress par stade."""
import numpy as np
import pandas as pd

from jimmy_data.outils import explorer_jours_toleres as ex

CAL = {"formule": "moyenne", "base": 0.0, "plafond": 25.0, "bornes": {"a": 20, "b": 50, "fin": 1000}}


def _clim(t_moy, **autres):
    t = np.array(t_moy, dtype=float)
    return {"t_moy": t, **{k: np.array(v, dtype=float) for k, v in autres.items()}}


def test_stade_borne_par_les_degres_jours():
    # Deux points : 10 °C par jour (cumuls 10, 20, … ) et 30 °C plafonnés à 25
    clim = _clim([[10, 30]] * 8, t_max=[[26, 26]] * 8, precip=[[1, 2]] * 8)
    regles = [("X", "CHAUD", "a", "b", "t_max", ">", 25.0), ("X", "PLUIE", "a", "b", "precip", "", None),
              ("X", "JAMAIS", "a", "fin", "t_max", ">", 25.0)]
    r = ex.indicateurs(clim, CAL, regles)
    # point 0 : 20 atteint au 2e jour (rang 1), 50 au 5e (rang 4) → rangs 1 à 3
    assert list(r["CHAUD"]) == [3.0, 1.0] and list(r["PLUIE"]) == [3.0, 2.0]
    assert np.isnan(r["JAMAIS"]).all()                      # stade de fin non atteint : non évaluable


def test_degres_jours_du_mais():
    clim = {"t_min": np.array([[10.0], [2.0]]), "t_max": np.array([[40.0], [6.0]])}
    assert list(ex.degres_jours(clim, "min_max", 6.0, 30.0)[:, 0]) == [14.0, 0.0]


def test_moyenne_et_quantiles_ignorent_les_absents():
    poids = np.array([[1.0, 3.0], [0.0, 1.0]])
    assert list(ex.moyenne_ponderee(np.array([2.0, 6.0]), poids)) == [5.0, 6.0]
    assert ex.moyenne_ponderee(np.array([2.0, np.nan]), poids)[0] == 2.0
    assert ex.quantiles_ponderes(np.array([1.0, 2.0, np.nan]), np.array([1.0, 1.0, 5.0]), [0.9]) == [2.0]


def test_anomalies_sans_tendance():
    r = pd.DataFrame({"code_dept": "77", "annee": range(2010, 2026), "rendement_q_ha": np.arange(16) + 60.0})
    assert np.allclose(ex.anomalies(r)["anomalie"], 0)
    assert ex.anomalies(r.head(5)).empty


def test_seuil_rejoue_sur_la_verification():
    t = pd.DataFrame({"annee": np.repeat(np.arange(2010, 2026), 20), "indicateur": np.tile(np.arange(20.0), 16)})
    t["anomalie"] = np.where(t["indicateur"] > 13, -10.0, 1.0)
    r = ex.evaluer_seuil(t, cumul=False)
    assert r["conclusion"] == "retrouvé sur la vérification" and r["effet_verification"] <= -3
    t.loc[t["annee"] >= 2018, "anomalie"] = 0.0             # l'effet disparaît sur les années de contrôle
    assert ex.evaluer_seuil(t, cumul=False)["conclusion"] == "non concluant"
