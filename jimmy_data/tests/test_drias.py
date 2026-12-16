"""Adaptateur DRIAS sans portail : petits fichiers NetCDF fabriqués sur une grille SAFRAN (y, x, lat/lon 2D)."""
import numpy as np
import pytest
import xarray as xr

from jimmy_data.adaptateurs import drias
from jimmy_data.stockage import Simulation, Stockage

GCM, RCM = "CNRM-CERFACS-CNRM-CM5", "CNRM-ALADIN63"
LAT2D = np.array([[48.40, 48.41, 48.42], [48.47, 48.48, 48.49]])
LON2D = np.array([[2.60, 2.71, 2.82], [2.59, 2.70, 2.81]])
VALEURS = {"tasminAdjust": (280.15, "K"), "tasmaxAdjust": (290.15, "K"), "tasAdjust": (285.15, "K"),
           "prtotAdjust": (1 / 86400, "kg m-2 s-1")}


def fichier(dossier, var, scen, a0, a1, calendrier="standard", attributs=True):
    fin = f"{a1}-12-30" if calendrier == "360_day" else f"{a1}-12-31"
    temps = xr.date_range(f"{a0}-01-01", fin, freq="D", calendar=calendrier, use_cftime=True)
    val, unite = VALEURS[var]
    data = np.full((len(temps), 2, 3), val, dtype="float32")
    data[:, 0, 0] = np.nan                                    # maille hors France
    ds = xr.Dataset({var: (("time", "y", "x"), data, {"units": unite})},
                    coords={"time": temps, "lat": (("y", "x"), LAT2D), "lon": (("y", "x"), LON2D)})
    if attributs:
        ds.attrs.update(driving_model_id=GCM, model_id=RCM, experiment_id=scen)
    nom = f"{var}_France_{GCM}_{RCM}_{scen}_METEO-FRANCE_ADAMONT-France_SAFRAN_day_{a0}0101-{a1}1231.nc"
    chemin = dossier / nom
    ds.to_netcdf(chemin)
    return chemin


@pytest.fixture
def fichiers(tmp_path):
    hist = [fichier(tmp_path, v, "historical", 2004, 2005) for v in VALEURS]
    rcp = [fichier(tmp_path, v, "rcp85", 2006, 2007) for v in VALEURS]
    return hist + rcp


def test_import_historique_rattache_au_rcp(tmp_path, fichiers):
    sto = Stockage(tmp_path / "data")
    res = drias.importer(sto, fichiers, bloc_annees=2)
    sim = Simulation("DRIAS", f"{GCM}_{RCM}", "RCP85")
    assert res == {sim: 5}                                     # 6 mailles dont 1 hors France
    serie = sto.lire_serie(sim, drias.id_point(48.41, 2.71))
    assert len(serie) == 365 + 365 + 365 + 365 + 1             # 2004 bissextile, historique puis RCP
    assert serie["t_min"].iloc[0] == pytest.approx(7.0, abs=1e-3)
    assert serie["precip"].iloc[0] == pytest.approx(1.0, abs=1e-3)
    assert sto.meta(sim)["calendrier"] == "standard" and len(sto.meta(sim)["fichiers"]) == 8


def test_zone_et_calendrier_360_jours(tmp_path):
    fs = [fichier(tmp_path, v, "rcp45", 2050, 2050, calendrier="360_day") for v in VALEURS]
    sto = Stockage(tmp_path / "data")
    zone = {"sud": 48.45, "nord": 49.0, "ouest": 2.0, "est": 3.0}
    res = drias.importer(sto, fs, zone=zone)
    sim = Simulation("DRIAS", f"{GCM}_{RCM}", "RCP45")
    assert res[sim] == 3                                       # seule la 2e rangée est dans la zone
    assert len(sto.lire_serie(sim, sto.points("DRIAS")["id_point"].iloc[0])) == 358
    meta = sto.meta(sim)
    assert meta["calendrier"] == "360_day" and meta["jours_hors_calendrier_2050_2050"] == 2


def test_modele_et_scenario_lus_dans_le_nom(tmp_path):
    f = fichier(tmp_path, "tasminAdjust", "rcp26", 2050, 2050, attributs=False)
    d = drias.decrire(f)
    assert (d.modele, d.scenario, d.colonne) == (f"{GCM}_{RCM}", "rcp26", "t_min")


def test_unite_inconnue_refusee(tmp_path):
    f = fichier(tmp_path, "tasminAdjust", "rcp85", 2050, 2050)
    with xr.open_dataset(f) as ds:
        ds = ds.load()
    ds["tasminAdjust"].attrs["units"] = "degF"
    autre = tmp_path / "autre.nc"
    ds.to_netcdf(autre)
    with pytest.raises(ValueError, match="Unité inconnue"):
        drias.importer(Stockage(tmp_path / "data"), [autre], modele="X_Y", scenario="rcp85")


def test_coordonnees_nan_et_periode_en_deux_fichiers(tmp_path, monkeypatch):
    """Vrai export France : lat/lon NaN hors France, RCP commandé en 2 périodes qui se recouvrent (2050)."""
    lat, lon = LAT2D.copy(), LON2D.copy()
    lat[0, 0] = lon[0, 0] = np.nan
    lat[1, 2] = lon[1, 2] = np.nan                       # valeurs présentes mais sans coordonnées
    monkeypatch.setitem(globals(), "LAT2D", lat)
    monkeypatch.setitem(globals(), "LON2D", lon)
    fs = [fichier(tmp_path, v, "historical", 2004, 2005) for v in VALEURS]
    fs += [fichier(tmp_path, v, "rcp45", 2006, 2007) for v in VALEURS]
    fs += [fichier(tmp_path, v, "rcp45", 2007, 2008) for v in VALEURS]     # 2007 dans les deux fichiers
    sto = Stockage(tmp_path / "data")
    sim = Simulation("DRIAS", f"{GCM}_{RCM}", "RCP45")
    assert drias.importer(sto, fs, bloc_annees=2) == {sim: 4}
    assert sto.meta(sim)["mailles_sans_coordonnees"] == 1 and not sto.points("DRIAS")["lat"].isna().any()
    serie = sto.lire_serie(sim, drias.id_point(48.41, 2.71))
    assert len(serie) == 366 + 365 + 365 + 365 + 366 and not serie["date"].duplicated().any()


def test_rattachement_ignore_les_points_sans_coordonnees():
    import pandas as pd
    from jimmy_data import rattachement
    points = pd.DataFrame({"id_point": ["P_nan_nan", "P_48.500_2.700"], "lat": [np.nan, 48.5], "lon": [np.nan, 2.7]})
    communes = [{"code": "77288", "nom": "Melun", "codeDepartement": "77", "centre": {"coordinates": [2.66, 48.54]}}]
    (l,) = rattachement.plus_proches(communes, points, "DRIAS")
    assert l["id_point"] == "P_48.500_2.700" and l["distance_km"] < 6
