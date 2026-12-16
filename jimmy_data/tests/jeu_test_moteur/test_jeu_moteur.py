"""T20 : le jeu de tests du moteur. Compare le calculateur à `attendus.json`, écrit à la main.

    pytest tests/jeu_test_moteur -v

Pour tester le VRAI moteur (plan 4), remplacer l'import de `simuler_cycle` & co. par ceux de `flora.calcul`,
avec la même signature : le jeu de séries et les résultats attendus ne changent pas.
"""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import generer_series  # noqa: E402
import oracle  # noqa: E402

ATTENDUS = json.loads((Path(__file__).parent / "attendus.json").read_text(encoding="utf-8"))
CULTURE = oracle.charger_culture()
SEMIS = date(2045, 3, 1)


@pytest.mark.parametrize("cle", list(generer_series.CAS))
def test_series_a_jour(cle):
    """Les CSV suivis par Git sont exactement ceux que génère generer_series.py (comparaison en mémoire, rien n'est écrit)."""
    chemin = Path(__file__).parent / "series" / f"{cle}.csv"
    # fins de ligne ignorées : Git sous Windows peut convertir LF en CRLF à l'extraction
    contenu = chemin.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
    assert contenu == generer_series.contenu(cle), f"{cle}.csv n'est pas à jour : relancer generer_series.py"


@pytest.mark.parametrize("cas", ATTENDUS["cycles"], ids=lambda c: c["cas"])
def test_cycle(cas):
    serie = oracle.lire_serie(Path(__file__).parent / "series" / f"{cas['serie']}.csv")
    culture = oracle.charger_culture(cas["culture"]) if "culture" in cas else CULTURE
    semis = date.fromisoformat(cas["semis"]) if "semis" in cas else SEMIS
    r = oracle.simuler_cycle(serie, culture, semis, poids=cas.get("poids"))
    for cle, attendu in cas["attendu"].items():
        obtenu = r[cle]
        if cle == "completude":
            obtenu = {k: list(v) for k, v in obtenu.items() if k in attendu}
        elif cle in ("niveaux", "agregats"):
            obtenu = {k: v for k, v in obtenu.items() if k in attendu}
        elif cle == "stades":
            obtenu = {k: list(v) for k, v in obtenu.items() if k in attendu}
        if cle == "score" and attendu is not None:
            assert obtenu == pytest.approx(attendu, abs=0.05), f"{cas['cas']} · {cle}"
        else:
            assert obtenu == attendu, f"{cas['cas']} · {cle}"


@pytest.mark.parametrize("ligne", ATTENDUS["niveaux"]["lignes"], ids=lambda l: "-".join(map(str, l)))
def test_niveau(ligne):
    a, s, sens, elim, attendu = ligne[:5]
    marges = ligne[5] if len(ligne) > 5 else None
    type_marge = "ABSOLUE" if marges else "RELATIVE"
    assert oracle.niveau(a, s, sens, elim, CULTURE["params"], type_marge, marges) == attendu


@pytest.mark.parametrize("t_min,t_max,t_moy,t_base,t_plafond,methode,attendu", ATTENDUS["degres_jours"]["lignes"])
def test_degres_jours(t_min, t_max, t_moy, t_base, t_plafond, methode, attendu):
    assert oracle.degres_jours(t_min, t_max, t_moy, t_base, t_plafond, methode) == pytest.approx(attendu)


def test_fenetre_semis():
    f = ATTENDUS["fenetre"]
    r = oracle.fenetre_semis([tuple(x) for x in f["scores"]], CULTURE["params"]["tolerance_fenetre"])
    assert r == f["attendu"]


@pytest.mark.parametrize("ligne", ATTENDUS["verdict"]["lignes"], ids=lambda l: "-".join(map(str, l)))
def test_verdict(ligne):
    meilleur, evaluable, attendu = ligne[:3]
    completude = ligne[3] if len(ligne) > 3 else 100
    assert oracle.verdict_simulation(meilleur, evaluable, CULTURE["params"], completude) == attendu
