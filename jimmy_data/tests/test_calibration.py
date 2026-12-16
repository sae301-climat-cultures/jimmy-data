"""Données de calibration : climat observé SAFRAN et rendements Agreste."""
import gzip

import numpy as np
import pytest

from jimmy_data.outils import exporter_rendements as rdt
from jimmy_data.outils import importer_safran as saf
from jimmy_data.stockage import Stockage


def _brut_safran(tmp_path, lignes):
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc" / "coordonnees_grille_safran_lambert-2-etendu.csv").write_text(
        "LAMBX (hm);LAMBY (hm);LAT_DG;LON_DG\n600;24010;48,3822;-4,96118\n760;24170;48,5386;-4,76561\n",
        encoding="utf-8")
    with gzip.open(tmp_path / "QUOT_SIM2_2021.csv.gz", "wt", encoding="utf-8") as f:
        f.write("LAMBX;LAMBY;DATE;PRENEI;PRELIQ;T;FF;TINF_H;TSUP_H\n" + "".join(lignes))
    return tmp_path


def test_safran_vers_series_e1(tmp_path):
    brut = _brut_safran(tmp_path, ["760;24170;20210102;0.5;1.0;4.0;1;2.0;6.0\n",
                                   "600;24010;20210101;0.0;0.4;9.9;2;9.5;10.9\n"])
    sto = Stockage(tmp_path / "obs")
    assert saf.importer(brut, sto, 2021, 2021) == (2, 365)
    serie = sto.lire_serie(saf.SIMULATION, "P_48.539_-4.766")
    jour = serie.iloc[1]
    assert (str(jour["date"]), jour["t_min"], jour["t_max"], jour["t_moy"], jour["precip"]) == (
        "2021-01-02", 2.0, 6.0, 4.0, 1.5)
    assert np.isnan(serie.iloc[0]["t_min"])                 # jour absent du fichier : vide, jamais inventé
    assert len(sto.points("SAFRAN")) == 2


def test_safran_refuse_un_doublon(tmp_path):
    ligne = "600;24010;20210101;0.0;0.4;9.9;2;9.5;10.9\n"
    with pytest.raises(ValueError):
        saf.importer(_brut_safran(tmp_path, [ligne, ligne]), Stockage(tmp_path / "obs"), 2021, 2021)


def _feuille():
    entete = ("LIB_REG2", "LIB_DEP", "LIB_SAA", "STATUT_QUALITE", "SURF_2024", "REND_2024", "PROD_2024")
    return [("titre",), entete,
            ("r", "077 - Seine-et-Marne", "01 - Blé tendre d'hiver et épeautre", "1", 100, 80, 8000),
            ("r", "077 - Seine-et-Marne", "03 - Total blé tendre (01 + 02)", "1", 110, 79, 8690),
            ("r", "077 - Seine-et-Marne", "14 - Maïs grain irrigué", "1", 10, 110, 1100),
            ("r", "077 - Seine-et-Marne", "15 - Maïs grain non irrigué", "1", 30, 90, 2700),
            ("r", "02A - Corse-du-Sud", "32 - Tournesol", "NC", None, None, None),
            ("r", "971 - Guadeloupe", "32 - Tournesol", "1", 1, 1, 1)]


def test_rendements_par_departement():
    lignes = rdt.lire(_feuille())
    par = {(l["code_dept"], l["culture"]): l for l in lignes}
    assert set(par) == {("77", "BLE_TENDRE_HIVER"), ("77", "MAIS_GRAIN_IRRIGUE"),
                        ("77", "MAIS_GRAIN_NON_IRRIGUE"), ("77", "MAIS_GRAIN")}
    assert par["77", "BLE_TENDRE_HIVER"]["rendement_q_ha"] == 80
    mais = par["77", "MAIS_GRAIN"]
    assert (mais["surface_ha"], mais["rendement_q_ha"], mais["origine"]) == (40, 95.0, "CALCULE")


def test_total_mais_non_calcule_si_une_production_manque():
    base = {"code_dept": "77", "annee": 2024, "surface_ha": 10, "rendement_q_ha": None}
    lignes = [{**base, "culture": "MAIS_GRAIN_IRRIGUE", "production_q": None},
              {**base, "culture": "MAIS_GRAIN_NON_IRRIGUE", "production_q": 900}]
    assert rdt.total_mais(lignes) == []


def test_reserve_utile_par_zone(tmp_path):
    import rasterio
    from rasterio.transform import from_origin
    from jimmy_data.outils import exporter_sols as sols
    # Grille de 4 × 4 pixels d'un centième de degré, en WGS84 ; un pixel sans valeur
    valeurs = np.full((4, 4), 100.0)
    valeurs[:, 2:] = 50.0
    valeurs[0, 0] = -1.7e308
    chemin = tmp_path / "ru.tif"
    with rasterio.open(chemin, "w", driver="GTiff", height=4, width=4, count=1, dtype="float64",
                       crs="EPSG:4326", transform=from_origin(2.0, 48.04, 0.01, 0.01), nodata=-1.7e308) as r:
        r.write(valeurs, 1)

    def carre(o, s, e, n):
        return {"type": "Polygon", "coordinates": [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}

    ouest, est = carre(2.0, 48.0, 2.02, 48.04), carre(2.02, 48.0, 2.04, 48.04)
    minuscule = carre(2.031, 48.001, 2.032, 48.002)                       # ne contient aucun centre de pixel
    somme, valides, total = sols.moyennes_par_zone(chemin, [ouest, est, minuscule])
    assert list(valides[:2]) == [7, 8] and list(total[:2]) == [8, 8]
    assert somme[0] / valides[0] == 100.0 and somme[1] / valides[1] == 50.0
    assert valides[2] >= 1 and somme[2] / valides[2] == 50.0


def test_reserve_utile_par_point():
    from jimmy_data.outils import exporter_sols as sols
    communes = {"A": {"ru_mm": 100.0, "n_pixels": 3}, "B": {"ru_mm": 60.0, "n_pixels": 1},
                "C": {"ru_mm": "", "n_pixels": 0}}
    lignes = sols.par_point(communes, [{"code_insee": c, "id_point": p} for c, p in
                                       (("A", "P1"), ("B", "P1"), ("C", "P2"))], "DRIAS")
    assert [(l["id_point"], l["ru_mm"], l["n_communes"]) for l in lignes] == [("P1", 90.0, 2), ("P2", "", 0)]


def test_communes_reprises_d_un_rattachement(tmp_path):
    from jimmy_data.outils.rattacher_communes import communes_d_un_rattachement
    f = tmp_path / "commune_point.csv"
    f.write_text("code_insee;nom;code_dept;lat_centre;lon_centre\n2A004;Ajaccio;2A;41.93;8.7\n", encoding="utf-8")
    assert communes_d_un_rattachement(f) == [
        {"code": "2A004", "nom": "Ajaccio", "codeDepartement": "2A", "centre": {"coordinates": [8.7, 41.93]}}]


def test_codes_departement():
    assert [rdt.code_departement(x) for x in ("001 - Ain", "02B - Haute-Corse", "095 - Val-d'Oise",
                                              "971 - Guadeloupe")] == ["01", "2B", "95", None]
