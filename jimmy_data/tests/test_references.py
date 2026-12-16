"""Contours des communes et catalogue des simulations."""
import pandas as pd
import pytest

from jimmy_data import catalogue_modeles
from jimmy_data.adaptateurs.open_meteo import MODELES
from jimmy_data.outils import exporter_catalogue, exporter_contours
from jimmy_data.stockage import Simulation, Stockage

CARRE = {"type": "Polygon", "coordinates": [[[2, 48], [3, 48], [3, 49], [2, 48]]]}


def _commune(code, dept):
    return {"code_insee": code, "nom": f"Commune {code}", "code_dept": dept}


def test_contours_par_departement():
    communes = {c: _commune(c, d) for c, d in (("77288", "77"), ("2A004", "2A"), ("77001", "77"))}
    contours = {"features": [
        {"properties": {"code": "77288"}, "geometry": CARRE},
        {"properties": {"code": "2A004"}, "geometry": CARRE},
        {"properties": {"code": "75101"}, "geometry": CARRE},          # arrondissement : hors référence
        {"properties": {"code": "77001"}, "geometry": None},           # géométrie vide : signalée
    ]}
    sorties, manquantes = exporter_contours.par_departement(contours, communes)
    assert sorted(sorties) == ["2A", "77"] and manquantes == ["77001"]
    assert sorties["77"][0]["properties"] == _commune("77288", "77")


def test_telechargement_refuse_une_page_d_erreur(tmp_path, monkeypatch):
    class Reponse:
        content = b"<html>302 Found</html>"
        def raise_for_status(self):
            pass
    monkeypatch.setattr(exporter_contours.requests, "get", lambda *a, **k: Reponse())
    with pytest.raises(ValueError):
        exporter_contours.telecharger("https://exemple.invalid/x.gz", tmp_path / "x.gz")
    assert not (tmp_path / "x.gz").exists()


def test_fiches_completes_et_compatibles_avec_la_base():
    modeles = ([("NEX_GDDP", m) for m in catalogue_modeles.NEX_INSTITUTION]
               + [("OPEN_METEO", m) for m in MODELES] + [("DRIAS", m) for m in catalogue_modeles.DRIAS])
    for source, modele in modeles:
        f = catalogue_modeles.fiche(source, modele)
        assert 0 < len(f["institut"]) <= 80 and f["resolution_km"] > 0 and len(modele) <= 60


def test_modele_inconnu_refuse():
    with pytest.raises(ValueError):
        catalogue_modeles.fiche("NEX_GDDP", "MODELE-INVENTE")


def test_catalogue_signale_une_simulation_qui_s_arrete_avant_2050(tmp_path):
    sto = Stockage(tmp_path)
    for scenario, fin in (("SSP245", "2014-12-31"), ("SSP585", "2100-12-31")):
        serie = pd.DataFrame({"date": ["1990-01-01", fin], "t_min": 1.0, "t_max": 2.0, "t_moy": 1.5, "precip": 0.0})
        sto.ecrire_serie(Simulation("NEX_GDDP", "HadGEM3-GC31-MM", scenario), "P_48.375_2.625", serie)
    lignes = exporter_catalogue.lignes(sto)
    assert [(l["scenario"], l["couvre_2050"], l["n_points"]) for l in lignes] == [
        ("SSP245", "non", 1), ("SSP585", "oui", 1)]
    assert lignes[0]["institut"] == "Met Office Hadley Centre (Royaume-Uni)"
