"""Adaptateur Open-Meteo : export E1/E3 (contratInterface §3 et §5), stockage, rattachement des communes (§4)."""
import csv

from jimmy_data.adaptateurs.open_meteo import (bilan_completude, id_point, importer_reponse, jours, lignes_e1)
from jimmy_data.export import COLONNES_E1, ecrire_csv
from jimmy_data.periodes import plage_periode
from jimmy_data.stockage import Simulation, Stockage
from jimmy_data.tests.test_openmeteo_client import FausseReponse, FausseSession, reponse_api


def test_1_csv_conforme_au_contrat(tmp_path):
    lignes = lignes_e1(reponse_api(), "MRI_AGCM3_2_S")
    ecrire_csv(tmp_path / "s.csv", lignes, COLONNES_E1)
    texte = (tmp_path / "s.csv").read_text(encoding="utf-8")
    assert texte.splitlines()[0] == "id_point;source;modele;scenario;date;t_min;t_max;t_moy;precip"
    assert texte.splitlines()[1] == "P_48.54_2.66;OPEN_METEO;MRI_AGCM3_2_S;HIGHRESMIP;2049-01-01;-1.20;4.80;1.70;0.00"
    assert len(lignes) == 3


def test_8_valeur_absente_champ_vide():
    lignes = lignes_e1(reponse_api(), "MRI_AGCM3_2_S")
    assert lignes[2]["t_min"] == ""


def test_variables_suffixees_par_modele():
    rep = reponse_api()
    rep["daily"] = {("time" if k == "time" else f"{k}_FGOALS_f3_H"): v for k, v in rep["daily"].items()}
    assert lignes_e1(rep, "FGOALS_f3_H")[0]["t_max"] == "4.80"


def test_doublons_supprimes_et_tri():
    rep = reponse_api(time=["2049-01-02", "2049-01-01", "2049-01-02"])
    assert [l["date"] for l in lignes_e1(rep, "M")] == ["2049-01-01", "2049-01-02"]


def test_id_point_deux_decimales():
    assert id_point(48.5, 2.6625) == "P_48.50_2.66"


def _serie_complete(a, b):
    debut, fin = plage_periode(a, b)
    t = jours(debut, fin)
    n = len(t)
    return {"latitude": 48.54, "longitude": 2.66,
            "daily": {"time": t, "temperature_2m_min": [1.0] * n, "temperature_2m_max": [5.0] * n,
                      "temperature_2m_mean": [3.0] * n, "precipitation_sum": [0.5] * n}}


def test_bilan_complet():
    b = bilan_completude(_serie_complete(2041, 2050), "M", 2041, 2050)
    assert b["n_attendues"] == b["n_presentes"] == 3836       # 2040-07-01 → 2050-12-31, bissextiles comprises
    assert b["t_dates"] == 100.0 and b["n_incoherences"] == 0


def test_9_incoherence_conservee_et_comptee():
    rep = _serie_complete(2041, 2050)
    i = rep["daily"]["time"].index("2049-08-15")
    rep["daily"]["temperature_2m_mean"][i] = 9.0               # t_moy > t_max, comme FGOALS au J1
    lignes = lignes_e1(rep, "M")
    assert next(l for l in lignes if l["date"] == "2049-08-15")["t_moy"] == "9.00"   # jamais corrigée
    b = bilan_completude(rep, "M", 2041, 2050)
    assert b["n_incoherences"] == 1 and "2049-08-15 (t_moy > t_max)" in b["commentaire"]


def test_bilan_trous_et_hors_plage():
    rep = _serie_complete(2041, 2050)
    d = rep["daily"]
    for k in d:
        del d[k][10]                                           # un jour manquant
    d["temperature_2m_min"][0] = None                          # une valeur absente
    b = bilan_completude(rep, "M", 2031, 2040)                 # une autre période : seule l'intersection compte
    assert b["n_hors_plage"] > 0 and b["n_presentes"] < b["n_attendues"]


def test_12_deux_communes_meme_point(tmp_path, monkeypatch):
    import jimmy_data.outils.rattacher_communes as rc
    communes = [
        {"nom": "Melun", "code": "77288", "codeDepartement": "77", "centre": {"coordinates": [2.6608, 48.5394]}},
        {"nom": "Saint-Fargeau-Ponthierry", "code": "77407", "codeDepartement": "77",
         "centre": {"coordinates": [2.5447, 48.5333]}},
    ]
    monkeypatch.setattr(rc, "communes_du_departement", lambda dept: communes)
    session = FausseSession(FausseReponse(200, reponse_api(n=1)), FausseReponse(200, reponse_api(n=1)))
    monkeypatch.setattr(rc.ClientOpenMeteo, "depuis_environnement",
                        classmethod(lambda cls, *a: cls(tmp_path / "cache", session=session)))
    monkeypatch.setattr("sys.argv", ["x", "--dept", "77", "--sortie", str(tmp_path)])
    rc.main()
    with open(tmp_path / "point_grille.csv", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f, delimiter=";"))) == 1
    with open(tmp_path / "commune_point.csv", encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    assert {l["id_point"] for l in lignes} == {"P_48.54_2.66"} and len(lignes) == 2


def test_rattachement_ecrit_la_source(tmp_path, monkeypatch):
    test_12_deux_communes_meme_point(tmp_path, monkeypatch)
    with open(tmp_path / "commune_point.csv", encoding="utf-8") as f:
        assert {l["source"] for l in csv.DictReader(f, delimiter=";")} == {"OPEN_METEO"}
    with open(tmp_path / "point_grille.csv", encoding="utf-8") as f:
        assert next(csv.DictReader(f, delimiter=";"))["altitude_m"] == "60.0"


def test_reponse_importee_dans_le_stockage(tmp_path):
    sto = Stockage(tmp_path)
    rep = reponse_api(time=["2049-01-02", "2049-01-01", "2049-01-02"])
    pid = importer_reponse(sto, rep, "MRI_AGCM3_2_S")
    sim = Simulation("OPEN_METEO", "MRI_AGCM3_2_S", "HIGHRESMIP")
    serie = sto.lire_serie(sim, pid)
    assert list(serie["date"].astype(str)) == ["2049-01-01", "2049-01-02"]       # doublon écarté, tri
    assert sto.points("OPEN_METEO")["altitude_m"].iloc[0] == 60.0
    assert sto.meta(sim)["calendrier"] == "standard"


def test_fin_de_serie_par_modele():
    from jimmy_data.adaptateurs import open_meteo as om
    assert om.fin_serie("MRI_AGCM3_2_S") == "2050-12-31"
    assert om.fin_serie("EC_Earth3P_HR") == "2050-01-01"          # T14 : plus aucune valeur après
    assert om.fin_serie("EC_Earth3P_HR", "2040-12-31") == "2040-12-31"


def test_departements_de_metropole():
    from jimmy_data.rattachement import departements
    tous = departements(["france"])
    assert len(tous) == 96 and "2A" in tous and "2B" in tous and "20" not in tous
    assert departements(["77", "77", "2a"]) == ["77", "2A"]


class SessionParPoint:
    """Répond selon la latitude demandée : l'ordre des appels parallèles n'importe pas."""
    def __init__(self):
        self.appels, self.verrou = [], __import__("threading").Lock()

    def get(self, url, params=None, timeout=None):
        with self.verrou:
            self.appels.append(dict(params))
        rep = reponse_api(n=3)
        rep["latitude"], rep["longitude"] = params["latitude"], params["longitude"]
        return FausseReponse(200, rep)


class SessionDecalee(SessionParPoint):
    """Comme l'API : redemander les coordonnées d'un point renvoie parfois le point voisin."""
    def get(self, url, params=None, timeout=None):
        with self.verrou:
            self.appels.append(dict(params))
        lat, lon = params["latitude"], params["longitude"]
        if (lat, lon) == (42.2, 8.7):            # le point redemandé → son voisin
            lon = 8.8
        elif (lat, lon) == (42.21, 8.69):        # centre de la commune rattachée → le point
            lat, lon = 42.2, 8.7
        rep = reponse_api(n=3)
        rep["latitude"], rep["longitude"] = lat, lon
        return FausseReponse(200, rep)


def _telecharger_decale(tmp_path, monkeypatch, communes: str | None):
    import jimmy_data.outils.telecharger_openmeteo as tc
    ref = tmp_path / "point_grille.csv"
    ref.write_text("id_point;lat_api;lon_api\nP_42.20_8.70;42.2;8.7\n", encoding="utf-8")
    if communes:
        (tmp_path / "commune_point.csv").write_text(
            "code_insee;lat_centre;lon_centre;id_point;distance_km\n" + communes, encoding="utf-8")
    session = SessionDecalee()
    monkeypatch.setattr(tc.ClientOpenMeteo, "depuis_environnement",
                        classmethod(lambda cls, *a: cls(tmp_path / "cache", session=session)))
    monkeypatch.setattr(tc, "Stockage", lambda: Stockage(tmp_path / "sto"))
    monkeypatch.setattr("sys.argv", ["x", "--reference", str(ref), "--sortie", str(tmp_path / "out"),
                                     "--modeles", "MRI_AGCM3_2_S", "--sans-csv"])
    tc.main()
    return Stockage(tmp_path / "sto").points_de(Simulation("OPEN_METEO", "MRI_AGCM3_2_S", "HIGHRESMIP"))


def test_point_recupere_par_le_centre_d_une_commune(tmp_path, monkeypatch):
    points = _telecharger_decale(tmp_path, monkeypatch, "2A001;42.21;8.69;P_42.20_8.70;1.40\n")
    assert points == ["P_42.20_8.70"]                       # rien sous l'identifiant du voisin


def test_reponse_d_un_autre_point_jamais_gardee(tmp_path, monkeypatch):
    assert _telecharger_decale(tmp_path, monkeypatch, None) == []


def test_bilan_signale_les_points_sans_serie(tmp_path):
    from jimmy_data.outils.bilan import points_sans_serie
    sto = Stockage(tmp_path)
    pid = importer_reponse(sto, reponse_api(), "MRI_AGCM3_2_S")
    sim = Simulation("OPEN_METEO", "MRI_AGCM3_2_S", "HIGHRESMIP")
    assert points_sans_serie(sto, sim, {pid, "P_42.20_8.70"}) == ["P_42.20_8.70"]


def test_telechargement_parallele_sans_csv(tmp_path, monkeypatch):
    import jimmy_data.outils.telecharger_openmeteo as tc
    ref = tmp_path / "point_grille.csv"
    ref.write_text("id_point;lat_api;lon_api\n" + "".join(
        f"P_4{k}.00_2.00;4{k}.0;2.0\n" for k in range(5)), encoding="utf-8")
    session = SessionParPoint()
    monkeypatch.setattr(tc.ClientOpenMeteo, "depuis_environnement",
                        classmethod(lambda cls, *a: cls(tmp_path / "cache", session=session)))
    monkeypatch.setattr(tc, "Stockage", lambda: Stockage(tmp_path / "sto"))
    monkeypatch.setattr("sys.argv", ["x", "--reference", str(ref), "--sortie", str(tmp_path / "out"),
                                     "--modeles", "MRI_AGCM3_2_S", "NICAM16_8S", "--paralleles", "3", "--sans-csv"])
    tc.main()
    sto = Stockage(tmp_path / "sto")
    assert len(session.appels) == 10
    for m in ("MRI_AGCM3_2_S", "NICAM16_8S"):
        assert len(sto.points_de(Simulation("OPEN_METEO", m, "HIGHRESMIP"))) == 5
    assert len(sto.points("OPEN_METEO")) == 5
    assert [f.name for f in (tmp_path / "out").iterdir()] == ["bilan_completude.csv"]   # pas de CSV E1
