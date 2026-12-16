"""Routes ajoutées pour le client du site : /v1/climate (comme Open-Meteo), /communes, /faits."""
import sqlite3

import pandas as pd
import pytest

from jimmy_data.api import creer_app
from jimmy_data.faits import FaitsEnBase, FaitsFichiers
from jimmy_data.stockage import Simulation, Stockage

OM = "OPEN_METEO"
M1, M2 = "MRI_AGCM3_2_S", "EC_Earth3P_HR"
DR = "CNRM-CERFACS-CNRM-CM5_CNRM-ALADIN63"


def serie(debut, jours, base):
    dates = pd.date_range(debut, periods=jours, freq="D")
    return pd.DataFrame({"date": dates, "t_min": base, "t_max": base + 10.0, "t_moy": base + 5.0, "precip": 1.5})


@pytest.fixture
def donnees(tmp_path):
    sto = Stockage(tmp_path)
    pts = pd.DataFrame({"id_point": ["P_48.50_2.70", "P_48.60_2.70", "P_43.60_1.40"],
                        "lat": [48.5, 48.6, 43.6], "lon": [2.7, 2.7, 1.4], "altitude_m": [80, 90, None]})
    sto.enregistrer_points(OM, pts)
    sto.enregistrer_points("DRIAS", pts)
    for p in pts["id_point"]:
        sto.ecrire_serie(Simulation(OM, M1, "HIGHRESMIP"), p, serie("2049-12-30", 5, 1.0))
        sto.ecrire_serie(Simulation(OM, M2, "HIGHRESMIP"), p, serie("2049-12-30", 5, 2.0))
        sto.ecrire_serie(Simulation("DRIAS", DR, "RCP45"), p, serie("2049-12-30", 5, 3.0))
        sto.ecrire_serie(Simulation("DRIAS", DR, "RCP85"), p, serie("2049-12-30", 5, 4.0))
    ref = tmp_path / "reference" / OM / "france"
    ref.mkdir(parents=True)
    (ref / "commune_point.csv").write_text(
        "code_insee;nom;code_dept;lat_centre;lon_centre;source;id_point;distance_km\n"
        "77288;Melun;77;48.5422;2.6553;OPEN_METEO;P_48.50_2.70;5.70\n"
        "77001;Achères-la-Forêt;77;48.3540;2.5720;OPEN_METEO;P_48.50_2.70;6.10\n"
        "31555;Toulouse;31;43.6045;1.4440;OPEN_METEO;P_43.60_1.40;0.40\n", encoding="utf-8")
    pre = tmp_path / "export" / "precalcul" / OM / "HIGHRESMIP" / "fact_indicateur"
    pre.mkdir(parents=True)
    for m in (M1, M2):
        (pre / f"{m}.csv").write_text(
            "id_point;culture;horizon;modele;verdict;completude\n"
            f"P_48.50_2.70;Blé tendre d'hiver (candidat);2041-2050;{m};VIABLE;99.5\n"
            f"P_48.50_2.70;Maïs grain (candidat);2041-2050;{m};RISQUE;99.5\n"
            f"P_43.60_1.40;Blé tendre d'hiver (candidat);2041-2050;{m};RISQUE;98.0\n", encoding="utf-8")
    return sto, tmp_path


@pytest.fixture
def c(donnees):
    sto, _ = donnees
    return creer_app(sto, debit_par_minute=1000, cle="").test_client()


CLIMAT = "/v1/climate?latitude=48.54&longitude=2.66&start_date=2049-12-31&end_date=2050-01-02"


def test_climat_un_modele_meme_forme_qu_open_meteo(c):
    r = c.get(f"{CLIMAT}&models={M1}&daily=temperature_2m_min,precipitation_sum&timezone=Europe/Paris")
    j = r.get_json()
    assert r.status_code == 200
    assert j["daily"] == {"time": ["2049-12-31", "2050-01-01", "2050-01-02"],
                          "temperature_2m_min": [1.0, 1.0, 1.0], "precipitation_sum": [1.5, 1.5, 1.5]}
    assert j["daily_units"] == {"time": "iso8601", "temperature_2m_min": "°C", "precipitation_sum": "mm"}
    assert (j["latitude"], j["longitude"], j["id_point"], j["source"], j["scenario"]) == \
           (48.5, 2.7, "P_48.50_2.70", OM, "HIGHRESMIP")
    assert j["elevation"] == 80.0 and 0 < j["distance_km"] < 6


def test_climat_plusieurs_modeles_cles_suffixees(c):
    j = c.get(f"{CLIMAT}&models={M1},{M2}&daily=temperature_2m_mean").get_json()
    assert j["daily"][f"temperature_2m_mean_{M1}"] == [6.0] * 3
    assert j["daily"][f"temperature_2m_mean_{M2}"] == [7.0] * 3


def test_climat_jours_hors_stock_a_null(c):
    j = c.get(f"/v1/climate?latitude=48.54&longitude=2.66&start_date=2050-01-02&end_date=2050-01-05"
              f"&models={M1}&daily=temperature_2m_max").get_json()
    assert j["daily"]["temperature_2m_max"] == [11.0, 11.0, None, None]


def test_climat_drias_demande_le_scenario(c):
    base = f"{CLIMAT}&models={DR}&daily=temperature_2m_min&source=DRIAS"
    r = c.get(base)
    assert r.status_code == 400 and r.get_json()["error"] is True and "scenario" in r.get_json()["reason"]
    j = c.get(f"{base}&scenario=RCP85").get_json()
    assert j["daily"]["temperature_2m_min"] == [4.0] * 3 and j["scenario"] == "RCP85"


@pytest.mark.parametrize("requete", [
    "/v1/climate?latitude=abc&longitude=2&start_date=2050-01-01&end_date=2050-01-02&models=X&daily=precipitation_sum",
    f"{CLIMAT}&models={M1}&daily=wind_speed_10m_max",                     # variable inconnue
    f"{CLIMAT}&models=INCONNU&daily=precipitation_sum",                    # modèle inconnu
    f"{CLIMAT}&daily=precipitation_sum",                                   # modèle manquant
    f"/v1/climate?latitude=48.5&longitude=2.7&start_date=2050-02-01&end_date=2050-01-01&models={M1}&daily=precipitation_sum",
    f"/v1/climate?latitude=45.0&longitude=6.0&start_date=2050-01-01&end_date=2050-01-02&models={M1}&daily=precipitation_sum",
])
def test_climat_refus_au_format_open_meteo(c, requete):
    r = c.get(requete)
    assert r.status_code == 400 and r.get_json()["error"] is True and r.get_json()["reason"]


def test_communes_par_departement(c):
    lignes = c.get("/communes?source=OPEN_METEO&departement=77").get_data(as_text=True).splitlines()
    assert len(lignes) == 3 and lignes[1].startswith("77288;Melun;77;")
    assert c.get("/communes?source=OPEN_METEO&departement=../x").status_code == 400
    assert c.get("/communes?source=INCONNUE").status_code == 404


def test_faits_par_departement_et_culture(c):
    r = c.get("/faits/fact_indicateur?source=OPEN_METEO&scenario=HIGHRESMIP&departement=77"
              "&culture=Blé tendre d'hiver (candidat)")
    lignes = r.get_data(as_text=True).splitlines()
    assert r.status_code == 200 and r.headers["X-Lignes"] == "2"
    assert lignes[0] == "id_point;culture;horizon;modele;verdict;completude"
    assert {l.split(";")[3] for l in lignes[1:]} == {M1, M2}
    assert all(l.startswith("P_48.50_2.70;") and l.endswith(";99.5") for l in lignes[1:])   # texte d'origine


def test_faits_filtres_et_refus(c):
    base = "/faits/fact_indicateur?source=OPEN_METEO&scenario=HIGHRESMIP"
    assert c.get(f"{base}&id_point=P_43.60_1.40&modele={M1}").headers["X-Lignes"] == "1"
    assert c.get(base).status_code == 400                              # ni département ni point
    assert c.get(f"{base}&id_point=../../x").status_code == 400
    assert c.get("/faits/inconnue?source=OPEN_METEO&scenario=HIGHRESMIP&departement=77").status_code == 404
    assert c.get("/faits/fact_semis?source=OPEN_METEO&scenario=HIGHRESMIP&departement=77").status_code == 404
    assert c.get("/faits/fact_indicateur?source=DRIAS&scenario=RCP45&id_point=P_48.50_2.70").status_code == 404
    assert c.get("/faits").get_json() == [{"source": OM, "scenario": "HIGHRESMIP",
                                           "tables": ["fact_indicateur"], "modeles": [M2, M1]}]


def test_cle_d_acces(donnees):
    sto, _ = donnees
    c = creer_app(sto, debit_par_minute=1000, cle="secret").test_client()
    assert c.get("/sante").status_code == 200
    assert c.get("/simulations").status_code == 401
    assert c.get("/simulations", headers={"X-Cle-API": "faux"}).status_code == 401
    assert c.get("/simulations", headers={"X-Cle-API": "secret"}).status_code == 200
    assert c.get("/simulations?apikey=secret").status_code == 200                   # comme Open-Meteo


def test_faits_en_base_rend_la_meme_chose_que_les_fichiers(donnees, tmp_path):
    """Le jour où les précalculs seront en base, la route rendra les mêmes lignes."""
    _, racine = donnees
    fichiers = FaitsFichiers(racine / "export" / "precalcul")
    db = tmp_path / "faits.sqlite"
    con = sqlite3.connect(db)
    df = fichiers.lire("fact_indicateur", OM, "HIGHRESMIP", points={"P_48.50_2.70", "P_43.60_1.40"})
    df.assign(source=OM, scenario="HIGHRESMIP").to_sql("fact_indicateur", con, index=False)
    con.close()
    base = FaitsEnBase(lambda: sqlite3.connect(db), schema="", style="qmark")
    filtres = dict(points={"P_48.50_2.70"}, culture="Blé tendre d'hiver (candidat)", modeles=[M1])
    attendu = fichiers.lire("fact_indicateur", OM, "HIGHRESMIP", **filtres)
    obtenu = base.lire("fact_indicateur", OM, "HIGHRESMIP", **filtres)
    pd.testing.assert_frame_equal(obtenu[attendu.columns].reset_index(drop=True), attendu)
    assert base.disponibles() == [{"source": OM, "scenario": "HIGHRESMIP",
                                   "tables": ["fact_indicateur"], "modeles": [M2, M1]}]

    c = creer_app(donnees[0], debit_par_minute=1000, faits=base, cle="").test_client()
    r = c.get("/faits/fact_indicateur?source=OPEN_METEO&scenario=HIGHRESMIP&departement=77")
    assert r.status_code == 200 and r.headers["X-Lignes"] == "4"
