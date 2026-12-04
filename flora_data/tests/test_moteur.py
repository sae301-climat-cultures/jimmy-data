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


def _culture_eau():
    regle = moteur.Regle(code="EAU_VEGETATIVE", stade=2, famille="EAU", variable=None, comparateur=None,
                         seuil_jour=None, agregat="satisfaction_eau", seuil_stade=0.7, sens="min_requis",
                         eliminatoire=False, type_marge="ABSOLUE", marges=(0, 0.7, 0.7))
    return moteur.Culture(nom="x", t_base=0, t_plafond=None, methode_dj="SIMPLE",
                          stades=[(1, "levee", 100.0), (2, "vegetatif", 900.0), (3, "fin", 600.0)],
                          regles=[regle], kc={1: 0.35, 2: 0.7, 3: 0.7}, p_eau=0.45)


def _serie_eau(pluie):
    d0 = date(2045, 4, 1)
    dates = [d0 + timedelta(days=i) for i in range(200)]
    return moteur.preparer_serie(dates, [12] * 200, [26] * 200, [19] * 200, [pluie] * 200)


PARAMS_EAU = dict(CULTURE["params"], duree_limite_cycle="190")


def test_eau_seche_risque_humide_ok():
    c = _culture_eau()
    sec = moteur.simuler(_serie_eau(0), c, np.array([0]), PARAMS_EAU, eau={"ru_mm": 60, "latitude": 45})
    humide = moteur.simuler(_serie_eau(10), c, np.array([0]), PARAMS_EAU, eau={"ru_mm": 60, "latitude": 45})
    assert sec.niveau[0, 0] == 1 and sec.agregat[0, 0] < 0.7 and sec.issue[0] == 1   # RISQUE, jamais mortel
    assert humide.niveau[0, 0] == 0 and humide.agregat[0, 0] == 1.0
    assert sec.score[0] == pytest.approx(70.0)


def test_eau_sans_reserve_utile_non_evaluee():
    r = moteur.simuler(_serie_eau(0), _culture_eau(), np.array([0]), PARAMS_EAU, eau={"ru_mm": None, "latitude": 45})
    assert r.niveau[0, 0] == -1 and r.issue[0] == 0 and r.score[0] == 100.0


def test_eau_grande_reserve_retarde_le_stress():
    c = _culture_eau()
    petite = moteur.simuler(_serie_eau(0), c, np.array([0]), PARAMS_EAU, eau={"ru_mm": 40, "latitude": 45})
    grande = moteur.simuler(_serie_eau(0), c, np.array([0]), PARAMS_EAU, eau={"ru_mm": 200, "latitude": 45})
    assert petite.agregat[0, 0] < grande.agregat[0, 0]


# --------------------------------------------------------------- conventions A7 et A8 (points-ouverts §5)
def test_a7_t_moy_gardee_si_t_min_ou_t_max_manque():
    """A7 : jour sans t_min ni t_max mais avec t_moy : t_moy gardée telle quelle, degrés-jours comptés (méthode
    SIMPLE), pas d'anomalie inventée faute de bornes."""
    d0 = date(2045, 4, 1)
    s = moteur.preparer_serie([d0, d0 + timedelta(days=1)], [np.nan, 5.0], [np.nan, 20.0], [15.0, 12.0], [0, 0])
    c = moteur.Culture(nom="x", t_base=0, t_plafond=None, methode_dj="SIMPLE", stades=[(1, "s", 10.0)], regles=[])
    dj, ok = moteur.degres_jours(s, c)
    assert ok.tolist() == [True, True]
    assert (dj // 2).tolist() == [15 * moteur.ECHELLE, 12 * moteur.ECHELLE]
    assert not s.anomalie[0]
    assert not s.present["t_min"][0] and s.present["t_moy"][0]


def test_a7_min_max_ignore_le_jour_sans_bornes():
    """A7, méthode MIN_MAX : sans t_min ni t_max, le jour ne compte pas (A11), même si t_moy est là."""
    d0 = date(2045, 4, 1)
    s = moteur.preparer_serie([d0], [np.nan], [np.nan], [15.0], [0])
    c = moteur.Culture(nom="x", t_base=6, t_plafond=30, methode_dj="MIN_MAX", stades=[(1, "s", 10.0)], regles=[])
    dj, ok = moteur.degres_jours(s, c)
    assert ok.tolist() == [False] and dj.tolist() == [0]


def test_a8_deux_blocs_de_meme_longueur_meilleur_score():
    """A8 : deux blocs de même longueur au-dessus du seuil : celui qui contient le meilleur score."""
    scores = [(100, 90.0), (107, 91.0), (114, 50.0), (121, 95.0), (128, 92.0)]
    f = moteur.fenetre_semis(scores, 10)          # seuil 85 : blocs [100, 107] et [121, 128]
    assert (f["debut"], f["fin"], f["date_semis_max"]) == (121, 128, 121)


def test_a8_egalite_parfaite_le_plus_precoce():
    """A8 : même longueur et même meilleur score : le premier bloc (le plus précoce)."""
    scores = [(100, 95.0), (107, 90.0), (114, 50.0), (121, 95.0), (128, 90.0)]
    f = moteur.fenetre_semis(scores, 10)
    assert (f["debut"], f["fin"]) == (100, 107)


def test_a8_le_plus_long_bloc_gagne_meme_moins_bon():
    """§5.3 : la longueur prime ; le meilleur score global peut être hors de la fenêtre retenue."""
    scores = [(100, 99.0), (107, 50.0), (114, 90.0), (121, 91.0), (128, 92.0)]
    f = moteur.fenetre_semis(scores, 10)          # seuil 89 : [100] et [114, 121, 128]
    assert (f["debut"], f["fin"], f["meilleur_score"]) == (114, 128, 99.0)
