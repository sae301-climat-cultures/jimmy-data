"""Export au format E1/E3 (contratInterface §3 et §5) et rattachement des communes (§4)."""
import csv

from flora_data.export_series import (COLONNES_E1, bilan_completude, ecrire_csv, id_point,
                                        jours, lignes_e1, plage_periode)
from flora_data.tests.test_openmeteo_client import FausseReponse, FausseSession, reponse_api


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
    import flora_data.outils.rattacher_communes as rc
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
