"""Référentiel candidat : cohérence avec les contraintes de la base."""
from jimmy_data.outils import preparer_referentiel as pr


def niveau(a, s, m_risque, m_letal_critique, m_letal, eliminatoire):
    """noteConception §5.1, marges absolues, maximum toléré."""
    e = a - s
    if e < -m_risque:
        return "OK"
    if e <= m_letal_critique:
        return "RISQUE"
    return "LETAL" if eliminatoire and e > m_letal else "CRITIQUE"


def test_aucun_jour_reste_ok():
    t = pr.tolerance(0, False)
    args = (t["seuil_stade"], t["m_risque"], t["m_critique"], t["m_letal"], False)
    assert [niveau(a, *args) for a in (0, 1, 2, 5)] == ["OK", "RISQUE", "CRITIQUE", "CRITIQUE"]


def test_regle_letale_au_premier_jour():
    t = pr.tolerance(3, True)
    args = (t["seuil_stade"], t["m_risque"], t["m_critique"], t["m_letal"], True)
    assert [niveau(a, *args) for a in (0, 1)] == ["OK", "LETAL"]


def test_jours_normaux_en_marge_relative():
    assert pr.tolerance(23, False) == {"seuil_stade": 23.0, "type_marge": "RELATIVE", "m_risque": None,
                                      "m_critique": None, "m_letal": None}


def test_stades_et_regles_coherents():
    for c in pr.CULTURES.values():
        b = list(pr.bornes(c["stades"]).values())
        assert b == sorted(b) and all(s[3] > 0 and s[1] <= s[2] for s in c["stades"])
    cles = [(r["culture"], r["ordre"], r["code"]) for r in pr.REGLES]
    assert len(cles) == len(set(cles))
    for r in pr.REGLES:
        assert 1 <= r["ordre"] <= len(pr.CULTURES[r["culture"]]["stades"]) and len(r["code"]) <= 30
        assert r["statut_source"] in {"VERIFIEE", "UNIQUE", "CONTRADICTOIRE", "NON_TROUVEE"}


def test_sql_marque_tout_en_test():
    non_relue = next(r for r in pr.REGLES if (r["culture"], r["ordre"], r["code"]) not in pr.RELUES)
    regle = {**non_relue, **pr.tolerance(0, False)}
    s = pr.sql([regle])
    inserts = [l for l in s.splitlines() if l.startswith("INSERT") and "profil_score" not in l]
    assert inserts and all(l.rstrip(");").endswith("true") for l in inserts)
    assert "verifie_par" not in inserts[-1] and "d''une longue série" in s     # règle non relue ; apostrophe échappée


def test_relecteur_seulement_sur_les_regles_relues():
    eau = pr.regle_eau_tournesol()                     # règle générée à part, hors REGLES
    cles = {(r["culture"], r["ordre"], r["code"]) for r in pr.REGLES + [eau]}
    assert set(pr.RELUES) <= cles
    s = pr.sql([{**r, **pr.tolerance(0, r["eliminatoire"])} for r in pr.REGLES] + [eau])
    inserts = [l for l in s.splitlines() if l.startswith("INSERT") and "profil_score" not in l]
    attendu = len(pr.RELUES) + sum(1 + len(pr.CULTURES[c]["stades"]) for c in pr.CULTURES_RELUES)
    assert sum("verifie_par" in l for l in inserts) == attendu
    assert all(l.rstrip(");").endswith("true") for l in inserts)


def test_regle_cycle_long():
    """Décision A5 : la durée semis-maturité au-delà du P90 est pénalisée, jamais létale."""
    r = pr.regle_cycle_long("MAIS_GRAIN", 181.4)
    assert r["agregat"] == "duree_cycle" and r["variable"] is None and r["comparateur"] is None
    assert r["ordre"] == len(pr.CULTURES["MAIS_GRAIN"]["stades"]) and not r["eliminatoire"]
    assert (r["seuil_stade"], r["m_risque"], r["m_critique"]) == (181.0, 0, 18.1)
    args = (r["seuil_stade"], r["m_risque"], r["m_critique"], r["m_letal"], False)
    assert [niveau(a, *args) for a in (180, 181, 199, 200, 400)] == ["OK", "RISQUE", "RISQUE", "CRITIQUE", "CRITIQUE"]
    s = pr.sql([r])
    assert "'duree_cycle'" in s and "'CYCLE_LONG'" in s


def test_profils_par_defaut():
    """Décision B9 : quatre familles à poids 1 par culture, méthode DEFAUT."""
    s = pr.sql([])
    profils = [l for l in s.splitlines() if l.startswith("INSERT INTO profil_score")]
    assert len(profils) == 4 * len(pr.CULTURES) and all("1, 'DEFAUT')" in l for l in profils)


def test_plafond_risque_jamais_critique():
    """Décision E5 : CHALEUR du tournesol ne dépasse jamais RISQUE, même avec beaucoup de jours."""
    import numpy as np
    from jimmy_data import moteur
    from jimmy_data.outils import preparer_referentiel as pr
    t = pr.plafonner_risque(pr.tolerance(2.0, False))
    assert (t["type_marge"], t["m_risque"], t["m_critique"], t["m_letal"]) == ("ABSOLUE", 0.2, 365, 365)
    r = moteur.Regle(code="CHALEUR", stade=1, famille="CHALEUR", variable="t_moy", comparateur=">", seuil_jour=28,
                     agregat="nb_jours", seuil_stade=t["seuil_stade"], sens="max_tolere", eliminatoire=False,
                     type_marge="ABSOLUE", marges=(t["m_risque"], t["m_critique"], t["m_letal"]))
    niv = moteur.niveaux(np.array([0, 1, 2, 3, 30, 200]), 1, r, {})
    assert list(niv) == [0, 0, 1, 1, 1, 1]
