"""Le précalcul (`jimmy_data.precalcul`) sur une série synthétique : lignes cohérentes entre elles."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

from jimmy_data import moteur, precalcul

CULTURE = moteur.Culture(
    nom="Test (candidat)", t_base=0, t_plafond=None, methode_dj="SIMPLE",
    stades=[(1, "levee", 100.0), (2, "floraison", 900.0), (3, "maturite", 1800.0)],
    regles=[moteur.Regle(code="GEL", stade=2, famille="FROID", variable="t_min", comparateur="<=", seuil_jour=-2.0,
                         agregat="nb_jours", seuil_stade=2, sens="max_tolere", eliminatoire=True,
                         type_marge="ABSOLUE", marges=(1, 3, 6))],
    saison="PRINTEMPS", semis_min=91, semis_max=121)


def _serie(gel_en_2035=False):
    d0, d1 = date(1990, 7, 1), date(2050, 12, 31)
    jours = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
    doy = np.array([d.timetuple().tm_yday for d in jours])
    t = 12 - 10 * np.cos(2 * np.pi * (doy - 15) / 365)
    tmin = t - 5
    if gel_en_2035:
        for i, d in enumerate(jours):
            if d.year == 2035 and d.month == 5 and d.day <= 20:
                tmin[i] = -8
    return pd.DataFrame({"date": jours, "t_min": tmin, "t_max": t + 5, "t_moy": t, "precip": np.full(len(t), 2.0)})


def test_lignes_coherentes():
    out = precalcul.calculer_serie("P_1_1", "M", _serie(), [CULTURE])
    assert len(out["fact_indicateur"]) == len(precalcul.PERIODES)
    assert len(out["fact_resume_climat"]) == len(precalcul.PERIODES)
    n_dates = len(precalcul._jours_semis(CULTURE, 7))
    assert len(out["fact_semis"]) == len(precalcul.PERIODES) * n_dates
    assert len(out["fact_stade"]) == len(precalcul.PERIODES) * n_dates * 3
    for ligne in out["fact_indicateur"]:
        d = dict(zip(precalcul.TABLES["fact_indicateur"], ligne))
        assert d["verdict"] == "VIABLE" and d["score_max"] == 100.0 and d["proba_reussite_max"] == 1.0
        assert d["n_cycles_evaluables"] == d["nb_annees_periode"]
    for ligne in out["fact_resume_climat"]:
        d = dict(zip(precalcul.TABLES["fact_resume_climat"], ligne))
        assert 729 < d["precip_cumul"] < 732 and d["jours_gel"] > 0


def test_un_gel_tue_les_cycles_d_une_annee():
    out = precalcul.calculer_serie("P_1_1", "M", _serie(gel_en_2035=True), [CULTURE])
    semis = [dict(zip(precalcul.TABLES["fact_semis"], l)) for l in out["fact_semis"]]
    p = [s for s in semis if s["horizon"] == "2031-2040"]
    assert any(s["n_letal"] == 1 and s["regle_bloquante"] == "GEL" and s["stade_bloquant"] == 2 for s in p)
    assert all(s["n_letal"] == 0 for s in semis if s["horizon"] == "2011-2020")


def test_jours_semis_a_cheval_sur_l_annee():
    c = moteur.Culture(nom="x", t_base=0, t_plafond=None, methode_dj="SIMPLE", stades=[], regles=[],
                       saison="HIVER", semis_min=350, semis_max=10)
    assert precalcul._jours_semis(c, 7) == [350, 357, 364, 6]
    assert precalcul._date_semis(c, 2030, 350) == date(2029, 12, 16)
    assert precalcul._date_semis(c, 2030, 6) == date(2030, 1, 6)


def test_jour_moyen_circulaire():
    s = moteur.serie_contigue(date(2030, 1, 1), *([np.zeros(800)] * 4))
    camp = np.array([2030, 2030])
    assert precalcul._jour_moyen(np.array([363, 367]), s, camp) == 1        # 30/12 et 03/01
    assert precalcul._jour_moyen(np.array([99, 101]), s, camp) == 101


def test_pas_de_contrainte_principale_sans_depassement():
    out = precalcul.calculer_serie("P_1_1", "M", _serie(), [CULTURE])
    stades = [dict(zip(precalcul.TABLES["fact_stade"], l)) for l in out["fact_stade"]]
    assert all(s["regle_principale"] is None for s in stades if s["n_risque"] + s["n_critique"] + s["n_letal"] == 0)
