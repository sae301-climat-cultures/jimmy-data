"""Contrôle qualité commun (E3), rattachement par source, bilan du stockage et API /bilans."""
import numpy as np
import pandas as pd
import pytest

from jimmy_data import qualite, rattachement
from jimmy_data.api import creer_app
from jimmy_data.outils import bilan as outil_bilan
from jimmy_data.periodes import HORIZONS, lire_libelle, plage_periode
from jimmy_data.stockage import Simulation, Stockage

SIM = Simulation("NEX_GDDP", "MRI-ESM2-0", "SSP245")


def serie(a, b, **valeurs):
    debut, fin = plage_periode(a, b)
    dates = pd.date_range(debut, fin, freq="D").date
    base = {"t_min": 1.0, "t_max": 5.0, "t_moy": 3.0, "precip": 0.5} | valeurs
    return pd.DataFrame({"date": dates, **{k: [v] * len(dates) for k, v in base.items()}})


def b(df, a=2041, f=2050, **kw):
    return qualite.bilan(df, id_point="P", source="S", modele="M", scenario="X", annee_debut=a, annee_fin=f, **kw)


def test_serie_complete():
    r = b(serie(2041, 2050))
    assert r["n_attendues"] == r["n_presentes"] == 3836 and r["t_dates"] == 100.0
    assert r["n_incoherences"] == 0 and r["commentaire"] == ""


def test_doublons_hors_plage_et_trous_comptes_sans_modifier_la_serie():
    df = serie(2041, 2050)
    apres = df.iloc[:3].assign(date=pd.date_range("2051-01-01", periods=3).date)    # après la période
    df = pd.concat([df.drop(index=[5, 6]), df.iloc[[10]], apres], ignore_index=True)
    df.loc[0, "precip"] = np.nan
    copie = df.copy()
    r = b(df)
    assert (r["n_doublons"], r["n_presentes"], r["t_precip"]) == (1, 3834, round(100 * 3833 / 3836, 1))
    assert r["n_hors_plage"] == 3
    pd.testing.assert_frame_equal(df, copie)   # jamais modifiée


def test_incoherences_et_vraisemblance_physique():
    df = serie(2041, 2050)
    df.loc[100, "t_moy"] = 9.0                 # t_moy > t_max
    df.loc[200, ["t_min", "t_max", "t_moy"]] = [280.0, 290.0, 285.0]   # K non converti
    df.loc[300, "precip"] = -0.2
    df.loc[400, "precip"] = 43200.0             # kg/m²/s multiplié deux fois
    r = b(df)
    assert r["n_incoherences"] == 4
    assert "(t_moy > t_max)" in r["commentaire"] and "température hors [-60 ; 60] °C" in r["commentaire"]
    assert "precip < 0" in r["commentaire"] and "precip > 500 mm" in r["commentaire"]


def test_calendrier_360_jours_signale():
    df = serie(2041, 2050)
    df = df[~df["date"].astype(str).str.endswith("-31")]
    r = b(df, calendrier="360_day")
    assert r["t_dates"] < 100 and r["commentaire"].startswith("calendrier de 360 jours")


def test_periodes():
    assert len(HORIZONS) == 13 and (2021, 2050) in HORIZONS and (2046, 2050) in HORIZONS
    assert lire_libelle("2071-2100") == (2071, 2100)
    with pytest.raises(ValueError):
        lire_libelle("2071-2101")
    assert qualite.periodes_couvertes(serie(2049, 2050), [(1991, 2020), (2041, 2050), (2046, 2050)]) == \
        [(2041, 2050), (2046, 2050)]
    assert qualite.niveau(93) == "CALCULABLE" and qualite.niveau(90) == "AVEC_RESERVE"
    assert qualite.niveau(50) == "NON_EVALUABLE"


def test_rattachement_au_point_le_plus_proche():
    points = pd.DataFrame({"id_point": ["P_48.375_2.625", "P_48.625_2.625", "P_48.625_2.875"],
                           "lat": [48.375, 48.625, 48.625], "lon": [2.625, 2.625, 2.875],
                           "altitude_m": [np.nan] * 3})
    melun = {"nom": "Melun", "code": "77288", "codeDepartement": "77", "centre": {"coordinates": [2.6608, 48.5394]}}
    [l] = rattachement.plus_proches([melun], points, "NEX_GDDP")
    assert l["id_point"] == "P_48.625_2.625" and l["source"] == "NEX_GDDP" and 0 < l["distance_km"] < 20
    assert rattachement.lignes_points(points, {l["id_point"]}, "NEX_GDDP")[0]["altitude_m"] == ""
    with pytest.raises(ValueError):
        rattachement.plus_proches([melun], points.iloc[0:0], "DRIAS")


@pytest.fixture
def stockage(tmp_path, monkeypatch):
    sto = Stockage(tmp_path)
    df = serie(2041, 2050)
    df.loc[100, "t_moy"] = 9.0
    sto.ecrire_serie(SIM, "P_48.375_2.625", df)
    sto.enregistrer_points("NEX_GDDP", pd.DataFrame({"id_point": ["P_48.375_2.625"], "lat": [48.375], "lon": [2.625]}))
    sto.ecrire_meta(SIM, {"calendrier": "noleap"})
    monkeypatch.setattr(outil_bilan, "DONNEES", tmp_path)
    monkeypatch.setattr(outil_bilan, "Stockage", lambda: sto)
    return sto


def test_outil_bilan_sur_le_stockage(stockage, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", "--periodes", "2051-2080"])
    outil_bilan.main()
    df = stockage.bilans(SIM)
    # série 2040-07-01 → 2050-12-31 : ni 2031-2040 (6 mois seulement) ni 2051-2080
    assert set(df["periode"]) == {"2021-2050", "2041-2050", "2041-2045", "2046-2050"}
    assert df.set_index("periode").loc["2021-2050", "t_dates"] < 40      # couverte en partie : bilan gardé
    ligne = df[df["periode"] == "2041-2050"].iloc[0]
    assert ligne["n_incoherences"] == 1 and "sans 29 février" in ligne["commentaire"]
    texte = (tmp_path / "export" / "bilan_completude.csv").read_text(encoding="utf-8").splitlines()
    assert texte[0] == ";".join(qualite.COLONNES_E3) and len(texte) == 5


def test_api_bilans(stockage, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x"])
    outil_bilan.main()
    c = creer_app(stockage, debit_par_minute=1000).test_client()
    base = "/bilans?source=NEX_GDDP&modele=MRI-ESM2-0&scenario=SSP245"
    r = c.get(f"{base}&periode=2041-2050&format=json")
    assert r.status_code == 200 and r.get_json()[0]["t_dates"] == 100.0
    lignes = c.get(base).get_data(as_text=True).splitlines()
    assert lignes[0].startswith("id_point;source;modele") and len(lignes) == 5
    assert c.get("/bilans?source=NEX_GDDP&modele=..&scenario=SSP245").status_code == 404


def test_bruit_float32_pas_une_incoherence():
    from jimmy_data.qualite import _motifs
    assert _motifs(10.0, 20.0, 20.00001, 0.0) == []          # DRIAS : t_moy = t_max au float32 près
    assert _motifs(10.0, 20.0, 20.1, 0.0) == ["t_moy > t_max"]   # Open-Meteo : écart réel au dixième
    assert _motifs(20.2, 20.0, 20.0, 0.0) == ["t_min > t_max", "t_moy < t_min"]


def test_bilan_parallele_identique(tmp_path):
    from jimmy_data.outils.bilan import bilan_simulation
    from jimmy_data.stockage import Simulation, Stockage
    sto, sim = Stockage(tmp_path), Simulation("NEX_GDDP", "M", "SSP245")
    dates = pd.date_range("2011-01-01", "2020-12-31").date
    for k in range(4):
        serie = pd.DataFrame({"date": dates, "t_min": 1.0, "t_max": 5.0 + k, "t_moy": 3.0, "precip": 0.5})
        serie.loc[k, "t_min"] = 9.0                                        # une incohérence par point
        sto.ecrire_serie(sim, f"P_4{k}.125_2.125", serie)
    periodes = [(2011, 2020), (2016, 2020)]
    seq, par = bilan_simulation(sto, sim, periodes), bilan_simulation(sto, sim, periodes, paralleles=2)
    assert len(seq) == 8 and seq["n_incoherences"].tolist() == [1, 0] * 4
    pd.testing.assert_frame_equal(seq, par)
