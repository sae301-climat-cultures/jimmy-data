"""Adaptateur NEX-GDDP-CMIP6 (NASA) → stockage FLORA-Data au format E1.

Accès : serveur THREDDS de la NASA (NCCS), service NetcdfSubset, qui découpe la zone demandée
avant l'envoi : on ne télécharge que la France, pas le globe. Sans compte, sans quota d'appels.
    catalogue : https://ds.nccs.nasa.gov/thredds/catalog/AMES/NEX/GDDP-CMIP6/<modele>/<scenario>/...
    découpe   : https://ds.nccs.nasa.gov/thredds/ncss/grid/<urlPath>?var=...&north=...
Fichiers annuels : <var>_day_<modele>_<scenario>_<membre>_gn_<annee>[_v1.1|_v1.2].nc
On prend toujours la version la plus récente d'un fichier.
Unités : tasmin, tasmax, tas en K → °C ; pr en kg·m⁻²·s⁻¹ → mm/jour.
Grille à 0,25°, longitudes de 0 à 360 : la France (-5,5 à 10 °E) est découpée en deux morceaux.
"""
from __future__ import annotations

import logging
import re
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import xarray as xr

from flora_data.adaptateurs.commun import calendrier, dates_reelles
from flora_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)

SOURCE = "NEX_GDDP"
BASE = "https://ds.nccs.nasa.gov/thredds"
RACINE_CATALOGUE = "AMES/NEX/GDDP-CMIP6"
VARIABLES = {"tasmin": "t_min", "tasmax": "t_max", "tas": "t_moy", "pr": "precip"}
FRANCE = {"sud": 41.0, "nord": 51.5, "ouest": -5.5, "est": 10.0}
FIN_HISTORIQUE = 2014
_FICHIER = re.compile(r"^(?P<var>\w+?)_day_(?P<modele>.+)_(?P<scen>historical|ssp\d{3})_(?P<membre>r\d+i\d+p\d+f\d+)_gn_"
                      r"(?P<annee>\d{4})(?:_v(?P<version>\d+(?:\.\d+)?))?\.nc$")


class ErreurNex(Exception):
    pass


def libelle_scenario(scenario: str) -> str:
    """ssp245 → SSP245 (valeur de dim_modele.scenario)."""
    return scenario.upper()


def id_point(lat: float, lon: float) -> str:
    return f"P_{lat:.3f}_{lon:.3f}"            # 3 décimales : centres de maille en x,125 / x,375...


def lon_0_360(lon: float) -> float:
    return lon % 360


class ClientNex:
    def __init__(self, dossier_brut: str | Path, session: requests.Session | None = None, delai_s: float = 120):
        self.dossier_brut = Path(dossier_brut)
        self.session = session or requests.Session()
        self.delai_s = delai_s

    # ---------------------------------------------------------------- catalogue THREDDS
    def _catalogue(self, chemin: str) -> ET.Element:
        r = self.session.get(f"{BASE}/catalog/{chemin}/catalog.xml", timeout=self.delai_s)
        if r.status_code != 200:
            raise ErreurNex(f"Catalogue introuvable ({r.status_code}) : {chemin}")
        return ET.fromstring(r.content)

    def membre(self, modele: str, scenario: str) -> str:
        """Membre d'ensemble disponible (r1i1p1f1 le plus souvent, r1i1p1f2 pour certains modèles)."""
        racine = self._catalogue(f"{RACINE_CATALOGUE}/{modele}/{scenario}")
        titres = [e.attrib.get("{http://www.w3.org/1999/xlink}title") or e.attrib.get("name", "")
                  for e in racine.iter() if e.tag.endswith("catalogRef")]
        membres = sorted(t for t in titres if re.fullmatch(r"r\d+i\d+p\d+f\d+", t or ""))
        if not membres:
            raise ErreurNex(f"Aucun membre pour {modele}/{scenario}")
        return membres[0]

    def fichiers(self, modele: str, scenario: str, membre: str, var: str) -> dict[int, str]:
        """{année: urlPath} en gardant la version la plus récente de chaque année."""
        racine = self._catalogue(f"{RACINE_CATALOGUE}/{modele}/{scenario}/{membre}/{var}")
        meilleurs: dict[int, tuple[float, str]] = {}
        for e in racine.iter():
            if not e.tag.endswith("dataset") or "urlPath" not in e.attrib:
                continue
            m = _FICHIER.match(e.attrib.get("name", ""))
            if not m or m["var"] != var:
                continue
            annee, version = int(m["annee"]), float(m["version"] or 1.0)
            if annee not in meilleurs or version > meilleurs[annee][0]:
                meilleurs[annee] = (version, e.attrib["urlPath"])
        return {a: v[1] for a, v in sorted(meilleurs.items())}

    # ---------------------------------------------------------------- découpe et téléchargement
    def _morceaux_longitude(self, zone: dict) -> list[tuple[float, float]]:
        o, e = lon_0_360(zone["ouest"]), lon_0_360(zone["est"])
        return [(o, e)] if o <= e else [(o, 359.999), (0.0, e)]

    def telecharger_annee(self, url_path: str, var: str, annee: int, zone: dict) -> xr.DataArray:
        """Découpe d'une année sur la zone, en °C ou mm/jour, longitudes en -180..180."""
        morceaux = []
        for k, (ouest, est) in enumerate(self._morceaux_longitude(zone)):
            cache = self.dossier_brut / url_path.replace("/", "__")
            cache = cache.with_name(f"{cache.stem}__{zone['sud']}_{zone['nord']}_{ouest}_{est}.nc")
            if not cache.exists():
                params = {"var": var, "north": zone["nord"], "south": zone["sud"], "west": ouest, "east": est,
                          "horizStride": 1, "time_start": f"{annee}-01-01T00:00:00Z",
                          "time_end": f"{annee}-12-31T23:59:59Z", "accept": "netcdf"}
                r = self.session.get(f"{BASE}/ncss/grid/{url_path}", params=params, timeout=self.delai_s)
                if r.status_code != 200:
                    raise ErreurNex(f"Découpe refusée ({r.status_code}) : {url_path}")
                cache.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False, suffix=".tmp") as f:
                    f.write(r.content)
                Path(f.name).replace(cache)                     # écriture atomique
            with xr.open_dataset(cache) as ds:
                morceaux.append(ds[var].load())
        da = xr.concat(morceaux, dim="lon") if len(morceaux) > 1 else morceaux[0]
        da = da.assign_coords(lon=((da["lon"] + 180) % 360) - 180).sortby("lon")
        return convertir(da, var)


def convertir(da: xr.DataArray, var: str) -> xr.DataArray:
    if var in ("tasmin", "tasmax", "tas"):
        return da - 273.15
    if var == "pr":
        return da * 86400.0
    raise ErreurNex(f"Variable inconnue : {var}")


def annees_par_scenario(scenario: str, debut: int, fin: int) -> list[tuple[str, int]]:
    """Une série SSP commence par la partie historique commune (1950-2014)."""
    return [("historical" if a <= FIN_HISTORIQUE else scenario, a) for a in range(debut, fin + 1)]


def importer(stockage: Stockage, client: ClientNex, modele: str, scenario: str,
             debut: int, fin: int, zone: dict = FRANCE, bloc_annees: int = 10) -> int:
    """Importe une simulation NEX sur la zone et la période ; renvoie le nombre de points écrits."""
    sim = Simulation(SOURCE, modele, libelle_scenario(scenario))
    taches = annees_par_scenario(scenario, debut, fin)
    catalogues, membres, points_vus = {}, {}, {}
    cal, jours_hors_calendrier = "standard", set()
    for i in range(0, len(taches), bloc_annees):
        bloc = taches[i:i + bloc_annees]
        tableaux = []
        for scen, annee in bloc:
            if scen not in membres:
                membres[scen] = client.membre(modele, scen)
            colonnes = {}
            for var, col in VARIABLES.items():
                cle = (scen, var)
                if cle not in catalogues:
                    catalogues[cle] = client.fichiers(modele, scen, membres[scen], var)
                if annee not in catalogues[cle]:
                    raise ErreurNex(f"Pas de fichier {var} {annee} pour {modele}/{scen}")
                colonnes[col] = client.telecharger_annee(catalogues[cle][annee], var, annee, zone)
            ds = xr.Dataset(colonnes)
            tableaux.append(ds.to_dataframe().reset_index())
        df = pd.concat(tableaux, ignore_index=True)
        df = df.dropna(subset=list(VARIABLES.values()), how="all")       # mer : aucune valeur
        # Calendriers de modèles : « noleap » (pas de 29 février) ou « 360_day » (30 février...).
        # Un jour qui n'existe pas dans le calendrier réel est écarté et compté (métadonnées) ;
        # un jour absent apparaît comme manquant dans le bilan de complétude.
        cal = calendrier(df["time"].values[:1])
        dates = dates_reelles(df["time"].values)
        if dates.isna().any():
            ecartes = set(df.loc[dates.isna().values, "time"].astype(str).str[:10])
            jours_hors_calendrier |= ecartes
            log.warning("%s %s : %d jours hors calendrier réel écartés", modele, sim.scenario, len(ecartes))
        df = df[dates.notna().values].copy()
        df["date"] = dates[dates.notna()].dt.date.values
        for (lat, lon), serie in df.groupby(["lat", "lon"]):
            pid = id_point(float(lat), float(lon))
            points_vus[pid] = (float(lat), float(lon))
            stockage.ecrire_serie(sim, pid, serie)
        log.info("%s %s : années %d-%d importées", modele, sim.scenario, bloc[0][1], bloc[-1][1])
    stockage.enregistrer_points(SOURCE, pd.DataFrame(
        [{"id_point": k, "lat": v[0], "lon": v[1]} for k, v in points_vus.items()]))
    stockage.ecrire_meta(sim, {
        "calendrier": cal, "membres": membres, "zone": zone,
        f"jours_hors_calendrier_{debut}_{fin}": len(jours_hors_calendrier),
        f"import_{debut}_{fin}": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    return len(points_vus)
