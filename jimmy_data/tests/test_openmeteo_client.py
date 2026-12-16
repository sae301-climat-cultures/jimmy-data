"""Plan de test du client Open-Meteo (clientApi.md §8). Aucun appel réseau : l'API est simulée."""
import json
import logging

import pytest
import requests

from jimmy_data.adaptateurs.openmeteo_client import (ClientOpenMeteo, ParametreInvalide, QuotaDepasse,
                                           ReponseInvalide, ServiceIndisponible)

CLE = "CLE-SECRETE-123"


def reponse_api(n=3, **remplacements):
    jours = [f"2049-01-0{i + 1}" for i in range(n)]
    daily = {"time": jours,
             "temperature_2m_min": [-1.2, 0.4, None][:n],
             "temperature_2m_max": [4.8, 6.1, 5.9][:n],
             "temperature_2m_mean": [1.7, 3.2, 2.8][:n],
             "precipitation_sum": [0.0, 2.3, 1.1][:n]}
    daily.update(remplacements)
    return {"latitude": 48.54, "longitude": 2.66, "elevation": 60.0, "daily": daily}


class FausseReponse:
    def __init__(self, statut, corps):
        self.status_code = statut
        self._corps = corps
        self.content = json.dumps(corps).encode()

    def json(self):
        return self._corps


class FausseSession:
    """Renvoie les réponses prévues dans l'ordre ; une exception dans la liste est levée."""
    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.appels = []

    def get(self, url, params=None, timeout=None):
        self.appels.append((url, dict(params)))
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def client(tmp_path, session, cle=None):
    attentes = []
    c = ClientOpenMeteo(tmp_path / "cache", cle_api=cle, session=session, attendre=attentes.append)
    return c, attentes


def appel(c):
    return c.serie_journaliere(48.54, 2.66, "2049-01-01", "2049-01-03", "MRI_AGCM3_2_S")


def fichiers_cache(tmp_path):
    return list((tmp_path / "cache").glob("*"))


def test_1_reponse_complete(tmp_path):
    c, _ = client(tmp_path, FausseSession(FausseReponse(200, reponse_api())))
    r = appel(c)
    assert r["daily"]["time"][0] == "2049-01-01"
    assert len(fichiers_cache(tmp_path)) == 1


def test_2_deuxieme_appel_depuis_le_cache(tmp_path):
    s = FausseSession(FausseReponse(200, reponse_api()))
    c, _ = client(tmp_path, s)
    appel(c); appel(c)
    assert len(s.appels) == 1


def test_3_http_400_sans_nouvel_essai(tmp_path):
    s = FausseSession(FausseReponse(400, {"error": True, "reason": "Invalid model"}))
    c, _ = client(tmp_path, s)
    with pytest.raises(ParametreInvalide, match="Invalid model"):
        appel(c)
    assert len(s.appels) == 1 and not fichiers_cache(tmp_path)


def test_4_http_429_arret_sans_cache(tmp_path):
    s = FausseSession(FausseReponse(429, {}))
    c, _ = client(tmp_path, s)
    with pytest.raises(QuotaDepasse):
        appel(c)
    assert len(s.appels) == 1 and not fichiers_cache(tmp_path)


def test_4bis_limite_par_minute_attendue(tmp_path):
    minute = FausseReponse(429, {"error": True, "reason": "Minutely API request limit exceeded. Please try again in one minute."})
    s = FausseSession(minute, minute, FausseReponse(200, reponse_api()))
    c, attentes = client(tmp_path, s)
    appel(c)
    assert len(s.appels) == 3 and attentes == [65, 65] and len(fichiers_cache(tmp_path)) == 1


def test_4ter_limite_par_heure_arrete_le_lot(tmp_path):
    s = FausseSession(FausseReponse(429, {"error": True, "reason": "Hourly API request limit exceeded."}))
    c, attentes = client(tmp_path, s)
    with pytest.raises(QuotaDepasse, match="Hourly"):
        appel(c)
    assert len(s.appels) == 1 and attentes == []


def test_5_erreur_serveur_puis_succes(tmp_path):
    s = FausseSession(FausseReponse(503, {}), FausseReponse(200, reponse_api()))
    c, attentes = client(tmp_path, s)
    appel(c)
    assert len(s.appels) == 2 and attentes == [2]


def test_6_abandon_apres_trois_nouveaux_essais(tmp_path):
    s = FausseSession(*[FausseReponse(500, {}) for _ in range(4)])
    c, attentes = client(tmp_path, s)
    with pytest.raises(ServiceIndisponible):
        appel(c)
    assert len(s.appels) == 4 and attentes == [2, 4, 8] and not fichiers_cache(tmp_path)


def test_6bis_erreur_reseau_reessayee(tmp_path):
    s = FausseSession(requests.ConnectionError("boom"), FausseReponse(200, reponse_api()))
    c, _ = client(tmp_path, s)
    appel(c)
    assert len(s.appels) == 2


def test_7_longueurs_differentes_rejetees(tmp_path):
    s = FausseSession(FausseReponse(200, reponse_api(precipitation_sum=[0.0, 1.0])))
    c, _ = client(tmp_path, s)
    with pytest.raises(ReponseInvalide, match="Longueurs"):
        appel(c)
    assert not fichiers_cache(tmp_path)


def test_7bis_variable_absente_rejetee(tmp_path):
    rep = reponse_api(); del rep["daily"]["temperature_2m_mean"]
    c, _ = client(tmp_path, FausseSession(FausseReponse(200, rep)))
    with pytest.raises(ReponseInvalide, match="absente"):
        appel(c)


def test_10_cle_absente_des_logs_et_du_cache(tmp_path, caplog):
    s = FausseSession(FausseReponse(503, {}), FausseReponse(200, reponse_api()))
    c, _ = client(tmp_path, s, cle=CLE)
    with caplog.at_level(logging.DEBUG):
        appel(c)
    assert s.appels[0][1]["apikey"] == CLE                 # la clé part bien à l'API...
    assert "customer-" in s.appels[0][0]
    assert CLE not in caplog.text                          # ...mais n'apparaît nulle part ailleurs
    for f in fichiers_cache(tmp_path):
        assert CLE not in f.read_text(encoding="utf-8")


def test_10bis_cle_absente_des_erreurs(tmp_path):
    c, _ = client(tmp_path, FausseSession(FausseReponse(400, {"reason": "x"})), cle=CLE)
    with pytest.raises(ParametreInvalide) as e:
        appel(c)
    assert CLE not in str(e.value)


def test_11_arret_pendant_ecriture_sans_fichier_partiel(tmp_path, monkeypatch):
    c, _ = client(tmp_path, FausseSession(FausseReponse(200, reponse_api())))

    def plante(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr("jimmy_data.adaptateurs.openmeteo_client.json.dump", plante)
    with pytest.raises(KeyboardInterrupt):
        appel(c)
    assert fichiers_cache(tmp_path) == []


def test_nom_de_cache_est_une_empreinte(tmp_path):
    c, _ = client(tmp_path, FausseSession(FausseReponse(200, reponse_api())))
    c.serie_journaliere(48.54, 2.66, "2049-01-01", "2049-01-03", "../../etc")
    (f,) = fichiers_cache(tmp_path)
    assert f.parent == tmp_path / "cache" and len(f.stem) == 64
