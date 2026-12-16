"""Extraction des paramètres par phase des fichiers plante STICS."""
import pytest

from jimmy_data.outils import extraire_stics as stics

PHASES = ["lev", "juv", "veg", "flo"]


def _plante(tmp_path, tgelveg10="-4.5", doublon="", variete="-4.0"):
    options = "".join(
        f'<option nomParam="codgel{p}" choix="2" nom="gel {p}"><choix code="1" nom="no"/>'
        f'<choix code="2" nom="yes"><param nom="tgel{p}10">{tgelveg10 if p == "veg" else "-4.0"}</param>'
        f'<param nom="tgel{p}90">-10</param></choix></option>' for p in PHASES)
    xml = (f'<fichierplt><formalisme nom="frost">{options}{doublon}</formalisme>'
           f'<tv><variete nom="A"><param nom="tgellev10">{variete}</param>'
           '<param nom="stlevdrp">700</param></variete><variete nom="B"><param nom="stlevdrp">800</param>'
           '</variete></tv></fichierplt>')
    f = tmp_path / "wheat_x_plt.xml"
    f.write_text(xml, encoding="utf-8")
    return f


def test_seuils_de_gel_par_phase(tmp_path):
    params, options = stics.lire_plante(_plante(tmp_path))          # stlevdrp varie : non extrait ici
    lignes = {l["phase"]: l for l in stics.seuils_phase(params, options)}
    assert (lignes["ADULTE"]["t_gel_10_c"], lignes["ADULTE"]["t_gel_90_c"], lignes["ADULTE"]["active"]) == (
        -4.5, -10.0, "yes")
    assert lignes["LEVEE"]["t_gel_10_c"] == -4.0


def test_valeurs_contradictoires_refusees(tmp_path):
    with pytest.raises(ValueError):
        stics.lire_plante(_plante(tmp_path, doublon='<param nom="tgellev10">-8</param>'))


def test_seuil_different_selon_la_variete_refuse(tmp_path):
    with pytest.raises(ValueError):
        stics.lire_plante(_plante(tmp_path, variete="-9"))


def test_parametre_de_gel_absent_refuse():
    with pytest.raises(ValueError):
        stics.seuils_phase({}, {})


def test_parametres_par_variete():
    lignes = stics.varietes([("Cultivar", "Parameter", "Value"), ("Syllon", "stlevamf", "234.19", "Major"),
                             ("Syllon", "cgrain", "0.04", "Major"), (None, None, None)])
    assert lignes == [{"culture": "BLE_TENDRE_HIVER", "variete": "Syllon", "parametre": "stlevamf",
                       "valeur": 234.2, "calibration": "Major"}]


def test_la_traçabilite_ne_pretend_pas_a_une_relecture():
    assert stics.SOURCE_BLE["methode_obtention"] == "FICHIER_MODELE" and stics.SOURCE_BLE["verifie_par"] == ""


def test_non_renseigne_et_option_desactivee(tmp_path):
    params, options = stics.lire_plante(_plante(tmp_path, tgelveg10="-999"))
    lignes = {l["phase"]: l for l in stics.seuils_phase(params, {**options, "codgelflo": "no"}, "MAIS")}
    assert lignes["ADULTE"]["t_gel_10_c"] == "" and lignes["FLORAISON_ET_APRES"]["active"] == "no"
    assert lignes["ADULTE"]["culture"] == "MAIS"


def test_varietes_d_un_fichier(tmp_path):
    lignes = stics.varietes_du_fichier(_plante(tmp_path), "COLZA")
    assert [(l["variete"], l["parametre"], l["valeur"]) for l in lignes] == [
        ("A", "stlevdrp", 700.0), ("B", "stlevdrp", 800.0)]
