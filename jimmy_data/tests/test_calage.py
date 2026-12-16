"""Préparation du jeu de calage : noms de départements et rendements Schauberger."""
from jimmy_data.outils import preparer_calage as pc


def test_cle_ignore_casse_accents_et_ponctuation():
    assert pc.cle("Hautes_pyrenees") == pc.cle("Hautes-Pyrénées") == "hautespyrenees"


def test_tous_les_departements_ont_un_nom_distinct():
    assert len(pc.NOMS) == 96
    assert len({pc.cle(n) for n in pc.NOMS.values()}) == 96


def test_lecture_schauberger(tmp_path):
    f = tmp_path / "maize_total_data_1900-2018_FILTERED.txt"
    f.write_text('"department";"year";"yield";"area";"production"\n'
                 '"Ain";2000;9.5;1000;9500\n'
                 '"Seine_SeineOise";1950;3.0;100;300\n'
                 '"Aisne";2001;NA;50;NA\n', encoding="utf-8")
    df = pc.lire_schauberger(f)
    assert df.to_dict("records") == [{"code_dept": "01", "annee": 2000, "rendement_q_ha": 95.0,
                                      "surface_ha": 1000, "source": "SCHAUBERGER"}]
