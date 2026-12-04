"""Le moteur (`flora_data.moteur`) face au jeu T20 : mêmes séries, mêmes résultats attendus que l'oracle.

Les attendus sont écrits à la main (`jeu_test_moteur/attendus.json`) ; ce fichier vérifie aussi que le moteur
vectorisé donne exactement les résultats de l'oracle, cycle par cycle, sur toutes les dates de semis possibles.
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

from flora_data import moteur

ICI = Path(__file__).parent / "jeu_test_moteur"
sys.path.insert(0, str(ICI))
import oracle  # noqa: E402

ATTENDUS = json.loads((ICI / "attendus.json").read_text(encoding="utf-8"))
CULTURE = oracle.charger_culture()
SEMIS = date(2045, 3, 1)


@pytest.mark.parametrize("cas", ATTENDUS["cycles"], ids=lambda c: c["cas"])
def test_cycle(cas):
    serie = oracle.lire_serie(ICI / "series" / f"{cas['serie']}.csv")
    culture = oracle.charger_culture(cas["culture"]) if "culture" in cas else CULTURE
    semis = date.fromisoformat(cas["semis"]) if "semis" in cas else SEMIS
    r = moteur.simuler_cycle(serie, culture, semis, poids=cas.get("poids"))
    for cle, attendu in cas["attendu"].items():
        obtenu = r[cle]
        if cle in ("completude", "stades"):
            obtenu = {k: list(v) for k, v in obtenu.items() if k in attendu}
        elif cle in ("niveaux", "agregats"):
            obtenu = {k: v for k, v in obtenu.items() if k in attendu}
        if cle == "score" and attendu is not None:
            assert obtenu == pytest.approx(attendu, abs=0.05), f"{cas['cas']} · {cle}"
        else:
            assert obtenu == attendu, f"{cas['cas']} · {cle}"


@pytest.mark.parametrize("limite", [120, 60, 30])
@pytest.mark.parametrize("cle", sorted({c["serie"] for c in ATTENDUS["cycles"]}))
def test_identique_a_l_oracle_sur_toutes_les_dates(cle, limite):
    """Toutes les dates de semis de la série, plusieurs limites de cycle : le moteur et l'oracle donnent le même
    résultat. Au-delà de la fin des données, l'oracle compte des jours absents (NON_BOUCLE) et le moteur ne conclut
    pas (NON_EVALUABLE, plus juste) : on ne compare que les dates dont la limite tombe dans la série."""
    serie = oracle.lire_serie(ICI / "series" / f"{cle}.csv")
    culture = oracle.charger_culture("culture_ble_test.json" if cle == "T12" else "culture_test.json")
    params = dict(culture["params"], duree_limite_cycle=str(limite))
    jours = sorted(serie)
    dates = [j for j in jours if j + timedelta(days=limite) <= jours[-1]]
    if not dates:
        pytest.skip("série plus courte que la limite")
    for d in dates:
        o = oracle.simuler_cycle(serie, culture, d, params)
        m = moteur.simuler_cycle(serie, culture, d, params)
        for k in ("issue", "stade_bloquant", "recolte", "n_anomalies", "niveaux", "agregats"):
            assert m[k] == o[k], f"{cle} semis {d} · {k} : moteur {m[k]} / oracle {o[k]}"
        assert (m["score"] is None) == (o["score"] is None)
        if o["score"] is not None:
            assert m["score"] == pytest.approx(o["score"], abs=0.05)
        assert {k: list(v) for k, v in m["stades"].items()} == {k: list(v) for k, v in o["stades"].items()}
        assert {k: list(v) for k, v in m["completude"].items()} == {k: list(v) for k, v in o["completude"].items()}


@pytest.mark.parametrize("ligne", ATTENDUS["niveaux"]["lignes"], ids=lambda l: "-".join(map(str, l)))
def test_niveau(ligne):
    a, s, sens, elim, attendu = ligne[:5]
    marges = ligne[5] if len(ligne) > 5 else None
    r = moteur.Regle(code="X", stade=1, famille="FROID", variable="t_min", comparateur="<=", seuil_jour=0,
                     agregat="nb_jours", seuil_stade=s, sens=sens, eliminatoire=elim,
                     type_marge="ABSOLUE" if marges else "RELATIVE", marges=tuple(marges) if marges else None)
    frac = moteur._fraction(a)
    niv = moteur.niveaux(np.array([frac.numerator]), frac.denominator, r, CULTURE["params"])
    assert moteur.ORDRE_NIVEAUX[niv[0]] == attendu


def test_fenetre_semis():
    f = ATTENDUS["fenetre"]
    r = moteur.fenetre_semis([tuple(x) for x in f["scores"]], CULTURE["params"]["tolerance_fenetre"])
    assert r == f["attendu"]


@pytest.mark.parametrize("ligne", ATTENDUS["verdict"]["lignes"], ids=lambda l: "-".join(map(str, l)))
def test_verdict(ligne):
    meilleur, evaluable, attendu = ligne[:3]
    completude = ligne[3] if len(ligne) > 3 else 100
    assert moteur.verdict_simulation(meilleur, evaluable, CULTURE["params"], completude) == attendu


def test_plusieurs_cycles_d_un_coup():
    """Le calcul vectorisé de plusieurs dates à la fois donne les mêmes résultats que date par date."""
    serie = oracle.lire_serie(ICI / "series" / "T03.csv")
    s = moteur.serie_depuis_dict(serie)
    c = moteur.culture_depuis_json(CULTURE)
    idx = np.arange(0, 40)
    tous = moteur.simuler(s, c, idx, CULTURE["params"])
    for i in idx:
        un = moteur.simuler(s, c, np.array([i]), CULTURE["params"])
        assert tous.issue[i] == un.issue[0]
        assert (np.isnan(tous.score[i]) and np.isnan(un.score[0])) or tous.score[i] == un.score[0]
        assert (tous.fin_stade[i] == un.fin_stade[0]).all()


def test_degres_jours_min_max_demi_milliemes():
    """MIN_MAX : (t_min + t_max) / 2 peut tomber sur un demi-millième ; le cumul reste exact."""
    d0 = date(2045, 1, 1)
    dates = [d0 + timedelta(days=i) for i in range(10)]
    s = moteur.preparer_serie(dates, [6.05] * 10, [10.0] * 10, [8.0] * 10, [0] * 10)
    c = moteur.Culture(nom="x", t_base=6, t_plafond=30, methode_dj="MIN_MAX", stades=[(1, "a", 2.025)], regles=[])
    dj, _ = moteur.degres_jours(s, c)
    assert dj[0] == 2 * 2025        # 2,025 degré-jour en demi-millièmes
    r = moteur.simuler(s, c, np.array([0]), CULTURE["params"])
    assert r.fin_stade[0, 0] == 1    # atteint exactement le premier jour compté
