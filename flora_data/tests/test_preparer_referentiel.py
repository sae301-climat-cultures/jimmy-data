"""Référentiel candidat : cohérence avec les contraintes de la base."""
from flora_data.outils import preparer_referentiel as pr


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
    inserts = [l for l in s.splitlines() if l.startswith("INSERT")]
    assert inserts and all(l.rstrip(");").endswith("true") for l in inserts)
    assert "verifie_par" not in inserts[-1] and "d''agriculture" in s        # règle non relue ; apostrophe échappée


def test_relecteur_seulement_sur_les_regles_relues():
    cles = {(r["culture"], r["ordre"], r["code"]) for r in pr.REGLES}
    assert set(pr.RELUES) <= cles
    s = pr.sql([{**r, **pr.tolerance(0, r["eliminatoire"])} for r in pr.REGLES])
    inserts = [l for l in s.splitlines() if l.startswith("INSERT")]
    attendu = len(pr.RELUES) + sum(1 + len(pr.CULTURES[c]["stades"]) for c in pr.CULTURES_RELUES)
    assert sum("verifie_par" in l for l in inserts) == attendu
    assert all(l.rstrip(");").endswith("true") for l in inserts)
