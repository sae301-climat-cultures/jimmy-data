"""Client de l'API Open-Meteo Climate (adaptateur Open-Meteo du service de données).

Conception : docs/conception/clientApi.md. Règles principales :
- une réponse n'est mise en cache que si elle est complète et cohérente dans sa structure ;
- la clé API n'apparaît jamais dans les logs, le cache ni les messages d'erreur ;
- HTTP 400 : pas de nouvel essai ; 5xx et réseau : jusqu'à 3 nouveaux essais (2 s, 4 s, 8 s) ;
- HTTP 429 : limite par minute → on attend une minute et on réessaie (une série 1990-2050 pèse
  ~1 580 appels pondérés, plus que les 600 par minute : l'API en accepte une puis bloque la minute) ;
  limite par heure ou par jour → QuotaDepasse, le lot s'arrête et reprendra par le cache.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

import requests

log = logging.getLogger(__name__)

URL_GRATUITE = "https://climate-api.open-meteo.com/v1/climate"
URL_CLE = "https://customer-climate-api.open-meteo.com/v1/climate"

VARIABLES = ("temperature_2m_min", "temperature_2m_max", "temperature_2m_mean", "precipitation_sum")
TAILLE_MAX_OCTETS = 50 * 1024 * 1024          # une série 1990-2050 pèse quelques Mo
ATTENTES_S = (2, 4, 8)                        # attente avant chaque nouvel essai (5xx, réseau)
ATTENTE_MINUTE_S = 65                         # 429 « Minutely API request limit exceeded »
PAUSES_MINUTE_MAX = 5                         # au-delà, la limite n'est plus celle de la minute


class ErreurOpenMeteo(Exception):
    """Erreur de base du client."""


class ParametreInvalide(ErreurOpenMeteo):
    """HTTP 400 : la requête est fausse, inutile de réessayer."""


class QuotaDepasse(ErreurOpenMeteo):
    """HTTP 429 : on arrête le lot ; le cache permet de reprendre plus tard."""


class ReponseInvalide(ErreurOpenMeteo):
    """Réponse reçue mais inexploitable (structure, longueurs, taille)."""


class ServiceIndisponible(ErreurOpenMeteo):
    """5xx ou erreur réseau persistante après tous les essais."""


class ClientOpenMeteo:
    def __init__(
        self,
        dossier_cache: str | os.PathLike,
        cle_api: Optional[str] = None,
        session: Optional[requests.Session] = None,
        delai_s: float = 30.0,
        attendre: Callable[[float], None] = time.sleep,
    ):
        self.dossier_cache = Path(dossier_cache)
        self.dossier_cache.mkdir(parents=True, exist_ok=True)
        self._cle_api = cle_api or None
        self.session = session or requests.Session()
        self.delai_s = delai_s
        self._attendre = attendre
        self.url = URL_CLE if self._cle_api else URL_GRATUITE
        self.nb_appels_reseau = 0

    @classmethod
    def depuis_environnement(cls, dossier_cache: str | os.PathLike | None = None) -> "ClientOpenMeteo":
        """Construit le client avec la clé lue dans OPENMETEO_API_KEY (fichier .env)."""
        if dossier_cache is None:
            dossier_cache = Path(os.environ.get("JIMMY_DATA_DIR", "data")) / "cache" / "openmeteo"
        return cls(dossier_cache, cle_api=os.environ.get("OPENMETEO_API_KEY"))

    # ------------------------------------------------------------------ public
    def serie_journaliere(self, latitude: float, longitude: float, debut: str, fin: str, modele: str) -> dict:
        """Réponse brute de l'API pour un point × un modèle, depuis le cache si possible."""
        params = {
            "latitude": round(float(latitude), 4),
            "longitude": round(float(longitude), 4),
            "start_date": debut,
            "end_date": fin,
            "models": modele,
            "daily": ",".join(VARIABLES),
            "timezone": "Europe/Paris",
            "cell_selection": "land",
            "disable_bias_correction": "false",
        }
        chemin = self._chemin_cache(params)
        if chemin.exists():
            return json.loads(chemin.read_text(encoding="utf-8"))["reponse"]

        reponse = self._appeler(params)
        valider_reponse(reponse, modele)
        self._ecrire_cache(chemin, params, reponse)
        return reponse

    # ------------------------------------------------------------------ interne
    def _chemin_cache(self, params: dict) -> Path:
        # Le nom de fichier est une empreinte : jamais une valeur fournie de l'extérieur.
        texte = json.dumps(params, sort_keys=True)
        return self.dossier_cache / (hashlib.sha256(texte.encode("utf-8")).hexdigest() + ".json")

    def _url_sans_cle(self, params: dict) -> str:
        return requests.Request("GET", self.url, params=params).prepare().url

    def _appeler(self, params: dict) -> dict:
        envoyes = dict(params)
        if self._cle_api:
            envoyes["apikey"] = self._cle_api
        url_log = self._url_sans_cle(params)

        derniere_erreur = "inconnue"
        for essai in range(len(ATTENTES_S) + 1):
            if essai > 0:
                self._attendre(ATTENTES_S[essai - 1])
            try:
                pauses = 0
                while True:
                    self.nb_appels_reseau += 1
                    r = self.session.get(self.url, params=envoyes, timeout=self.delai_s)
                    if r.status_code != 429 or pauses >= PAUSES_MINUTE_MAX or "minut" not in _raison(r).lower():
                        break
                    pauses += 1
                    log.info("Limite par minute atteinte : pause de %d s", ATTENTE_MINUTE_S)
                    self._attendre(ATTENTE_MINUTE_S)
            except requests.RequestException as e:
                derniere_erreur = type(e).__name__          # jamais str(e) : il peut contenir l'URL avec la clé
                log.warning("Erreur réseau (%s) sur %s, essai %d", derniere_erreur, url_log, essai + 1)
                continue

            if r.status_code == 200:
                if len(r.content) > TAILLE_MAX_OCTETS:
                    raise ReponseInvalide(f"Réponse trop volumineuse ({len(r.content)} octets) pour {url_log}")
                try:
                    return r.json()
                except ValueError:
                    raise ReponseInvalide(f"Réponse non JSON pour {url_log}")
            if r.status_code == 400:
                raison = _raison(r)
                log.error("Paramètre invalide : %s (%s)", raison, url_log)
                raise ParametreInvalide(f"{raison} ({url_log})")
            if r.status_code == 429:
                raise QuotaDepasse(f"Quota dépassé : {_raison(r)} ({url_log})")
            if 500 <= r.status_code < 600:
                derniere_erreur = f"HTTP {r.status_code}"
                log.warning("%s sur %s, essai %d", derniere_erreur, url_log, essai + 1)
                continue
            raise ErreurOpenMeteo(f"HTTP {r.status_code} inattendu ({url_log})")

        raise ServiceIndisponible(f"Abandon après {len(ATTENTES_S)} nouveaux essais : {derniere_erreur} ({url_log})")

    def _ecrire_cache(self, chemin: Path, params: dict, reponse: dict) -> None:
        contenu = {
            "params": params,                                   # sans la clé API
            "url_sans_cle": self._url_sans_cle(params),
            "date_appel": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "reponse": reponse,
        }
        # Écriture atomique : fichier temporaire puis renommage.
        fd, tmp = tempfile.mkstemp(dir=self.dossier_cache, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(contenu, f)
            os.replace(tmp, chemin)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise


def _raison(r: requests.Response) -> str:
    try:
        return str(r.json().get("reason", "sans raison"))
    except ValueError:
        return "sans raison"


def valider_reponse(reponse: dict, modele: str) -> None:
    """Rejette toute réponse dont la structure ne permet pas un export fiable."""
    for cle in ("latitude", "longitude", "daily"):
        if cle not in reponse:
            raise ReponseInvalide(f"Champ « {cle} » absent ({modele})")
    daily = reponse["daily"]
    if "time" not in daily or not daily["time"]:
        raise ReponseInvalide(f"daily.time absent ou vide ({modele})")
    n = len(daily["time"])
    for v in VARIABLES:
        cle = v if v in daily else f"{v}_{modele}"
        if cle not in daily:
            raise ReponseInvalide(f"Variable {v} absente ({modele})")
        if len(daily[cle]) != n:
            raise ReponseInvalide(f"Longueurs différentes : {cle} a {len(daily[cle])} valeurs pour {n} dates ({modele})")
