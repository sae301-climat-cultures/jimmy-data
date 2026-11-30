"""Tests FLORA-Data sans réseau : le THREDDS de la NASA est simulé avec de petits fichiers NetCDF."""
import io
import re
import threading
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from flora_data.adaptateurs import nex_gddp as nex
from flora_data.api import creer_app
from flora_data.stockage import Simulation, Stockage

MODELE = "MRI-ESM2-0"
LATS = np.array([48.375, 48.625])
LONS_0_360 = np.array([358.875, 359.125, 359.375, 359.625, 359.875, 0.125, 0.375])   # à cheval sur 0°
VERROU_NETCDF = threading.Lock()    # l'écriture NetCDF en mémoire n'est pas sûre entre fils


def catalogue_membres(*membres):
    refs = "".join(f'<catalogRef xlink:title="{m}" xlink:href="{m}/catalog.xml"/>' for m in membres)
    return (f'<catalog xmlns="http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0" '
            f'xmlns:xlink="http://www.w3.org/1999/xlink"><dataset name="x">{refs}</dataset></catalog>').encode()


def catalogue_fichiers(var, scen, membre, annees):
    ds = ""
    for a in annees:
        for suffixe in ("", "_v1.1"):        # deux versions : il faut prendre v1.1
            nom = f"{var}_day_{MODELE}_{scen}_{membre}_gn_{a}{suffixe}.nc"
            ds += f'<dataset name="{nom}" urlPath="AMES/NEX/GDDP-CMIP6/{MODELE}/{scen}/{membre}/{var}/{nom}"/>'
    return (f'<catalog xmlns="http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0">'
            f'<dataset name="x">{ds}</dataset></catalog>').encode()


def netcdf(var, annee, ouest, est, calendrier="standard"):
    lons = LONS_0_360[(LONS_0_360 >= ouest) & (LONS_0_360 <= est)]
    fin = f"{annee}-12-30" if calendrier == "360_day" else f"{annee}-12-31"
    temps = xr.date_range(f"{annee}-01-01", fin, freq="D", calendar=calendrier, use_cftime=True)
    base = {"tasmin": 280.15, "tasmax": 290.15, "tas": 285.15, "pr": 1 / 86400}[var]
    data = np.full((len(temps), len(LATS), len(lons)), base, dtype="float32")
    if 358.875 in lons:
        data[:, 0, 0] = np.nan                           # une seule maille en mer (48,375 N ; -1,125 E)
    da = xr.DataArray(data, dims=("time", "lat", "lon"), coords={"time": temps, "lat": LATS, "lon": lons}, name=var)
    with VERROU_NETCDF:
        return xr.Dataset({var: da}).to_netcdf()        # octets (format NetCDF classique)


class Rep:
    def __init__(self, contenu, statut=200):
        self.content, self.status_code = contenu, statut


class FauxThredds:
    def __init__(self, calendrier="standard"):
        self.appels, self.calendrier = [], calendrier

    def get(self, url, params=None, timeout=None):
        self.appels.append((url, params))
        m = re.search(r"/catalog/AMES/NEX/GDDP-CMIP6/[^/]+/(\w+)/catalog.xml$", url)
        if m:
            return Rep(catalogue_membres("r1i1p1f1", "r2i1p1f1"))
        m = re.search(r"/catalog/AMES/NEX/GDDP-CMIP6/[^/]+/(\w+)/(r\w+)/(\w+)/catalog.xml$", url)
        if m:
            scen, membre, var = m.groups()
            annees = range(1950, 2015) if scen == "historical" else range(2015, 2101)
            return Rep(catalogue_fichiers(var, scen, membre, annees))
        if "/ncss/grid/" in url:
            assert url.endswith("_v1.1.nc"), "la version la plus récente doit être choisie"
            assert params.get("temporal") == "all" and "time_start" not in params    # pas de date : calendrier 360 j
            annee = int(re.search(r"_(\d{4})(?:_v[\d.]+)?\.nc$", url).group(1))
            return Rep(netcdf(params["var"], annee, params["west"], params["east"], self.calendrier))
        return Rep(b"", 404)


@pytest.fixture
def env(tmp_path):
    sto = Stockage(tmp_path / "data")
    faux = FauxThredds()
    return sto, nex.ClientNex(tmp_path / "data" / "brut", session=faux), faux


def test_import_conversions_et_mer(env):
    sto, client, faux = env
    n = nex.importer(sto, client, MODELE, "ssp245", 2014, 2015, bloc_annees=1)
    assert n == len(LATS) * len(LONS_0_360) - 1                       # la maille en mer est écartée
    sim = Simulation("NEX_GDDP", MODELE, "SSP245")
    assert sto.simulations() == [sim]
    pts = sto.points("NEX_GDDP")
    assert pts["lon"].min() < 0 < pts["lon"].max()                     # longitudes ramenées en -180..180
    serie = sto.lire_serie(sim, pts["id_point"].iloc[0])
    assert len(serie) == 365 * 2                                       # 2014 (historique) + 2015 (ssp245)
    ligne = serie.iloc[0]
    assert ligne["t_min"] == pytest.approx(7.0, abs=1e-3)              # 280,15 K → 7 °C
    assert ligne["precip"] == pytest.approx(1.0, abs=1e-3)             # 1/86400 kg/m²/s → 1 mm/jour


def test_france_decoupee_en_deux_morceaux_et_cache(env):
    sto, client, faux = env
    nex.importer(sto, client, MODELE, "ssp585", 2050, 2050)
    decoupes = [p for u, p in faux.appels if "/ncss/" in u]
    assert len(decoupes) == 4 * 2                                      # 4 variables × 2 morceaux de longitude
    assert {(p["west"], p["east"]) for p in decoupes} == {(354.5, 359.999), (0.125, 10.0)}
    nex.importer(sto, client, MODELE, "ssp585", 2050, 2050)            # relance : tout vient du cache
    assert len([u for u, p in faux.appels if "/ncss/" in u]) == 8


class ThreddsCouture(FauxThredds):
    """Imite le défaut réel : étiquettes de longitude fabriquées depuis la borne ouest."""
    def get(self, url, params=None, timeout=None):
        r = super().get(url, params, timeout)
        if "/ncss/grid/" in url and params["west"] < 1:
            import tempfile, os
            fd, chemin = tempfile.mkstemp(suffix=".nc"); os.close(fd)
            Path(chemin).write_bytes(r.content)
            with xr.open_dataset(chemin) as ds:
                ds = ds.load().assign_coords(lon=360 + params["west"] + 0.25 * np.arange(ds.sizes["lon"]))
            os.remove(chemin)
            r = Rep(ds.to_netcdf())
        return r


def test_longitudes_hors_grille_refusees(tmp_path):
    sto = Stockage(tmp_path / "data")
    client = nex.ClientNex(tmp_path / "data" / "brut", session=ThreddsCouture())
    with pytest.raises(nex.ErreurNex, match="hors de la grille"):
        nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)
    assert not list((tmp_path / "data" / "brut").glob("*0.125_10.0.nc"))    # rien de faux en cache


def test_sur_la_grille():
    assert nex.sur_la_grille([0.125, 0.375, 9.875], 0.125, 10.0)
    assert not nex.sur_la_grille([360.0, 360.25], 0.0, 10.0)
    assert not nex.sur_la_grille([0.25, 0.5], 0.125, 10.0)
    assert nex.sur_la_grille([2.375, 3.625], 2.35, 3.6)          # maille qui déborde de la zone (cas réel du 77)
    assert not nex.sur_la_grille([2.375, 4.125], 2.35, 3.6)


def test_calendrier_360_jours(tmp_path):
    sto = Stockage(tmp_path / "data")
    client = nex.ClientNex(tmp_path / "data" / "brut", session=FauxThredds("360_day"))
    nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)
    sim = Simulation("NEX_GDDP", MODELE, "SSP245")
    serie = sto.lire_serie(sim, sto.points("NEX_GDDP")["id_point"].iloc[0])
    assert len(serie) == 358            # 12 mois de 30 jours, moins les 29 et 30 février qui n'existent pas en 2050
    meta = sto.meta(sim)
    assert meta["calendrier"] == "360_day" and meta["jours_hors_calendrier_2050_2050"] == 2
    assert meta["membres"] == {"ssp245": "r1i1p1f1"}


class ThreddsCapricieux(FauxThredds):
    """Répond 504 aux deux premières découpes, comme la passerelle de la NASA."""
    def __init__(self, echecs=2):
        super().__init__()
        self.echecs = echecs

    def get(self, url, params=None, timeout=None):
        if "/ncss/grid/" in url and self.echecs > 0:
            self.echecs -= 1
            self.appels.append((url, params))
            return Rep(b"", 504)
        return super().get(url, params, timeout)


def test_reprise_sur_erreur_passagere(tmp_path):
    sto = Stockage(tmp_path / "data")
    faux = ThreddsCapricieux(echecs=2)
    client = nex.ClientNex(tmp_path / "data" / "brut", session=faux, attente_s=0)
    nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)
    assert len([u for u, p in faux.appels if "/ncss/" in u]) == 8 + 2     # 2 essais de plus, puis tout passe
    assert sto.simulations() == [Simulation("NEX_GDDP", MODELE, "SSP245")]


def test_telechargement_parallele(tmp_path):
    sto = Stockage(tmp_path / "data")
    faux = FauxThredds()
    client = nex.ClientNex(tmp_path / "data" / "brut", session=faux)
    nex.importer(sto, client, MODELE, "ssp245", 2049, 2050, paralleles=4)
    assert len([u for u, p in faux.appels if "/ncss/" in u]) == 2 * 4 * 2       # années × variables × morceaux
    serie = sto.lire_serie(Simulation("NEX_GDDP", MODELE, "SSP245"), sto.points("NEX_GDDP")["id_point"].iloc[0])
    assert len(serie) == 365 * 2


def test_abandon_apres_le_dernier_essai(tmp_path):
    sto = Stockage(tmp_path / "data")
    client = nex.ClientNex(tmp_path / "data" / "brut", session=ThreddsCapricieux(echecs=99), essais=3, attente_s=0)
    with pytest.raises(nex.ErreurNex, match="504"):
        nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)


def test_stockage_refuse_les_chemins(tmp_path):
    sto = Stockage(tmp_path)
    with pytest.raises(ValueError):
        sto.lire_serie(Simulation("NEX_GDDP", "../..", "SSP245"), "P_1_1")


@pytest.fixture
def api(env):
    sto, client, _ = env
    nex.importer(sto, client, MODELE, "ssp245", 2049, 2050)
    return creer_app(sto, debit_par_minute=1000).test_client(), sto


def test_api_simulations_et_points(api):
    c, sto = api
    assert c.get("/simulations").get_json() == [{"source": "NEX_GDDP", "modele": MODELE, "scenario": "SSP245"}]
    r = c.get("/points?source=NEX_GDDP")
    assert len(r.get_json()) == 13
    assert "NaN" not in r.get_data(as_text=True)          # altitude inconnue : null, JSON valide
    assert c.get("/points?source=INCONNUE").status_code == 404


def test_api_series_csv_e1(api):
    c, sto = api
    pid = sto.points("NEX_GDDP")["id_point"].iloc[0]
    r = c.get(f"/series?source=NEX_GDDP&modele={MODELE}&scenario=SSP245&id_point={pid}&debut=2050-01-01&fin=2050-01-03")
    lignes = r.get_data(as_text=True).splitlines()
    assert r.status_code == 200 and lignes[0] == "id_point;source;modele;scenario;date;t_min;t_max;t_moy;precip"
    assert lignes[1] == f"{pid};NEX_GDDP;{MODELE};SSP245;2050-01-01;7.00;17.00;12.00;1.00" and len(lignes) == 4


def test_api_valide_les_parametres(api):
    c, sto = api
    pid = sto.points("NEX_GDDP")["id_point"].iloc[0]
    base = f"/series?source=NEX_GDDP&modele={MODELE}&scenario=SSP245"
    assert c.get(f"{base}&id_point=../../etc").status_code == 404
    assert c.get(f"/series?source=NEX_GDDP&modele=..%2F..&scenario=SSP245&id_point={pid}").status_code == 404
    assert c.get(f"{base}&id_point={pid}&debut=2050-13-01").status_code == 400
    assert c.get(f"{base}&id_point={pid}&debut=2050-02-01&fin=2050-01-01").status_code == 400
    assert c.get("/evaluation").status_code == 501


def test_api_limite_de_debit(env):
    sto, _, _ = env
    c = creer_app(sto, debit_par_minute=3).test_client()
    codes = [c.get("/sante").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_plusieurs_simulations_triees(tmp_path):
    sto = Stockage(tmp_path / "data")
    serie = pd.DataFrame({"date": ["2050-01-01"], "t_min": [1.0], "t_max": [2.0], "t_moy": [1.5], "precip": [0.0]})
    for sim in [Simulation("OPEN_METEO", "MRI_AGCM3_2_S", "HIGHRESMIP"), Simulation("NEX_GDDP", MODELE, "SSP245"),
                Simulation("NEX_GDDP", MODELE, "SSP585")]:
        sto.ecrire_serie(sim, "P_48.625_2.625", serie)
    assert [s.source for s in sto.simulations()] == ["NEX_GDDP", "NEX_GDDP", "OPEN_METEO"]


def test_nom_de_fichier_grille_gr():
    # CNRM-CM6-1, IPSL-CM6A-LR, EC-Earth3 : grille « gr » (vu sur le catalogue réel le 27/11/2026)
    m = nex._FICHIER.match("tasmin_day_CNRM-CM6-1_historical_r1i1p1f2_gr_1990_v2.0.nc")
    assert m and m["modele"] == "CNRM-CM6-1" and m["annee"] == "1990" and m["version"] == "2.0"
    assert nex._FICHIER.match("pr_day_MRI-ESM2-0_ssp245_r1i1p1f1_gn_2050.nc")["var"] == "pr"


def test_comparer_sources_une_simulation_par_modele():
    from flora_data.outils.comparer_sources import une_par_modele
    sims = [Simulation("NEX_GDDP", MODELE, "SSP585"), Simulation("NEX_GDDP", MODELE, "SSP245"),
            Simulation("DRIAS", "CNRM-CM5_ALADIN63", "RCP85"), Simulation("DRIAS", "CNRM-CM5_ALADIN63", "RCP45")]
    assert {(s.source, s.scenario) for s in une_par_modele(sims)} == {("NEX_GDDP", "SSP245"), ("DRIAS", "RCP45")}


def test_import_limite_aux_points_gardes(env):
    sto, client, _ = env
    tous = nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)
    sim = Simulation("NEX_GDDP", MODELE, "SSP245")
    garder = set(sto.points_de(sim)[:3])
    sto2 = Stockage(sto.racine.parent / "filtre")
    assert nex.importer(sto2, client, MODELE, "ssp245", 2050, 2050, garder=garder) == 3 < tous
    assert set(sto2.points_de(sim)) == garder and set(sto2.points("NEX_GDDP")["id_point"]) == garder


def test_restreindre_points_hors_communes(env):
    from flora_data.outils.restreindre_points import restreindre
    sto, client, _ = env
    n = nex.importer(sto, client, MODELE, "ssp245", 2050, 2050)
    sim = Simulation("NEX_GDDP", MODELE, "SSP245")
    garder = set(sto.points_de(sim)[:2])
    assert restreindre(sto, "NEX_GDDP", garder, None, appliquer=False) == (n - 2, 2)
    assert len(sto.points_de(sim)) == n                                   # sans --appliquer : rien ne bouge
    assert restreindre(sto, "NEX_GDDP", garder, None, appliquer=True) == (n - 2, 2)
    assert set(sto.points_de(sim)) == garder and set(sto.points("NEX_GDDP")["id_point"]) == garder
