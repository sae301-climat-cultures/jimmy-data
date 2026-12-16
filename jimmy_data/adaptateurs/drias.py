"""Adaptateur DRIAS-2020 (Météo-France) → stockage Jimmy-Data au format E1.

Accès : il n'y a pas d'API. On commande les données sur le portail DRIAS (compte obligatoire),
puis on importe ici les fichiers NetCDF téléchargés. Ce que l'adaptateur attend, d'après les
conventions CORDEX / DRIAS-2020, vérifié le 27/11/2026 sur un vrai export (CNRM-CM5 / ALADIN63,
historique + RCP4.5 + RCP8.5, formulaire « données quotidiennes corrigées [format Netcdf] ») :
dimensions (time, j, i), lat/lon 2D, X/Y Lambert en variables de données, unités « K » et
« kg.m-2.s-1 », attributs driving_model_id / model_id / experiment_id renseignés.
Le portail n'accepte qu'une requête de données quotidiennes par commande : une commande par simulation.
  - variables corrigées ADAMONT : tasminAdjust, tasmaxAdjust, tasAdjust, prtotAdjust (ou prAdjust) ;
    on accepte aussi les noms sans « Adjust » ;
  - grille SAFRAN (8 km, Lambert II étendu) : dimensions (y, x) ou (j, i), avec des variables
    2D lat/lon ; une grille régulière lat/lon 1D marche aussi ;
  - unités lues dans l'attribut « units » (K ou °C ; kg·m⁻²·s⁻¹ ou mm/jour). Une unité inconnue
    arrête l'import : on ne devine jamais ;
  - modèle et scénario lus dans les attributs globaux (driving_model_id, model_id, experiment_id),
    sinon dans le nom du fichier : <var>_France_<GCM>_<RCM>_<scenario>_..._day_<debut>-<fin>.nc ;
  - historique (jusqu'en 2005) et RCP (à partir de 2006) dans des fichiers séparés : la partie
    historique est rattachée à chaque scénario RCP du même modèle, comme pour NEX-GDDP.
Calendriers 360 jours ou sans 29 février (certains modèles régionaux) : mêmes règles que NEX.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from jimmy_data import qualite
from jimmy_data.adaptateurs.commun import calendrier, dates_reelles, vers_unites_contrat
from jimmy_data.stockage import Simulation, Stockage

log = logging.getLogger(__name__)

SOURCE = "DRIAS"
PREFIXES = {"tasmin": "t_min", "tasmax": "t_max", "tas": "t_moy", "prtot": "precip", "pr": "precip"}
NOMS_LAT = ("lat", "latitude", "nav_lat")
NOMS_LON = ("lon", "longitude", "nav_lon")
_SCENARIO = re.compile(r"^(historical|rcp\d{2})$", re.IGNORECASE)


class ErreurDrias(Exception):
    pass


@dataclass(frozen=True)
class Fichier:
    chemin: Path
    variable: str          # nom dans le fichier, ex. tasminAdjust
    colonne: str           # colonne E1, ex. t_min
    modele: str            # <GCM>_<RCM>
    scenario: str          # historical, rcp26, rcp45, rcp85


def _ouvrir(chemin: Path) -> xr.Dataset:
    """Dates décodées en cftime : seuls ces objets représentent un calendrier 360 jours ou sans 29 février."""
    return xr.open_dataset(chemin, decode_times=xr.coders.CFDatetimeCoder(use_cftime=True))


def id_point(lat: float, lon: float) -> str:
    """3 décimales (≈ 100 m) : largement assez pour distinguer les mailles SAFRAN de 8 km."""
    return f"P_{lat:.3f}_{lon:.3f}"


def _colonne(nom_variable: str) -> str | None:
    base = re.sub(r"adjust$", "", nom_variable, flags=re.IGNORECASE).lower()
    return PREFIXES.get(base)


def _depuis_nom(nom: str) -> tuple[str | None, str | None]:
    """(modele, scenario) tirés du nom de fichier, ou None."""
    morceaux = Path(nom).stem.split("_")
    i_scen = next((i for i, m in enumerate(morceaux) if _SCENARIO.match(m)), None)
    if i_scen is None:
        return None, None
    debut = morceaux.index("France") + 1 if "France" in morceaux[:i_scen] else 1
    modele = "_".join(morceaux[debut:i_scen]) or None
    return modele, morceaux[i_scen].lower()


def decrire(chemin: str | Path, modele: str | None = None, scenario: str | None = None) -> Fichier:
    """Identifie la variable, le modèle et le scénario d'un fichier DRIAS."""
    chemin = Path(chemin)
    with _ouvrir(chemin) as ds:
        candidates = [(v, _colonne(v)) for v in ds.data_vars if "time" in ds[v].dims and _colonne(v)]
        if len(candidates) != 1:
            raise ErreurDrias(f"{chemin.name} : une seule variable climatique attendue, trouvé "
                              f"{[v for v, _ in candidates] or 'aucune'}")
        variable, colonne = candidates[0]
        a = ds.attrs
        gcm, rcm = a.get("driving_model_id"), a.get("model_id")
        modele_attr = f"{gcm}_{rcm}" if gcm and rcm else None
        scen_attr = str(a.get("experiment_id", "")).lower() or None
    modele_nom, scen_nom = _depuis_nom(chemin.name)
    modele = modele or modele_attr or modele_nom
    scenario = (scenario or scen_attr or scen_nom or "").lower()
    if not modele or not _SCENARIO.match(scenario):
        raise ErreurDrias(f"{chemin.name} : modèle ou scénario introuvable ; préciser --modele et --scenario")
    modele = re.sub(r"[^A-Za-z0-9_.\-]", "-", modele)        # devient un nom de dossier du stockage
    return Fichier(chemin, variable, colonne, modele, scenario)


def _coordonnees(ds: xr.Dataset, variable: str) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Dimensions spatiales de la variable et lat/lon de chaque maille, aplaties dans le même ordre."""
    dims = [d for d in ds[variable].dims if d != "time"]
    nlat = next((n for n in NOMS_LAT if n in ds.variables), None)
    nlon = next((n for n in NOMS_LON if n in ds.variables), None)
    if not nlat or not nlon:
        raise ErreurDrias("Coordonnées lat/lon introuvables dans le fichier")
    lat, lon = xr.broadcast(ds[nlat], ds[nlon])
    lat = lat.transpose(*[d for d in dims if d in lat.dims])
    lon = lon.transpose(*[d for d in dims if d in lon.dims])
    if list(lat.dims) != dims:
        raise ErreurDrias(f"Grille inattendue : variable {dims}, coordonnées {list(lat.dims)}")
    return dims, lat.values.ravel(), lon.values.ravel()


def _lire_bloc(f: Fichier, annee_debut: int, annee_fin: int, masque: np.ndarray | None):
    """Valeurs (temps × mailles) converties, dates réelles, calendrier, lat/lon des mailles."""
    with _ouvrir(f.chemin) as ds:
        dims, lat, lon = _coordonnees(ds, f.variable)
        annees = ds["time"].dt.year.values                       # pas de sel() par date : 31/12 absent en 360 jours
        da = ds[f.variable].isel(time=np.flatnonzero((annees >= annee_debut) & (annees <= annee_fin)))
        if da.sizes["time"] == 0:
            return None
        valeurs = da.transpose("time", *dims).values.reshape(da.sizes["time"], -1).astype("float64")
        valeurs = vers_unites_contrat(valeurs, da.attrs.get("units"), f.colonne)
        temps = da["time"].values
    if masque is not None:
        valeurs, lat, lon = valeurs[:, masque], lat[masque], lon[masque]
    return valeurs, temps, lat, lon


def _annees(f: Fichier) -> tuple[int, int]:
    with _ouvrir(f.chemin) as ds:
        t = ds["time"].values
        return int(str(t[0])[:4]), int(str(t[-1])[:4])


def regrouper(fichiers: list[Fichier]) -> dict[Simulation, list[Fichier]]:
    """Simulation (modèle × scénario RCP) → fichiers, l'historique du même modèle compris."""
    par_modele: dict[str, list[Fichier]] = defaultdict(list)
    for f in fichiers:
        par_modele[f.modele].append(f)
    sims = {}
    for modele, fs in par_modele.items():
        rcps = sorted({f.scenario for f in fs if f.scenario != "historical"})
        for scen in rcps or ["historical"]:
            sims[Simulation(SOURCE, modele, scen.upper())] = [f for f in fs if f.scenario in (scen, "historical")]
    return sims


def importer(stockage: Stockage, chemins: list[str | Path], zone: dict | None = None, bloc_annees: int = 5,
             modele: str | None = None, scenario: str | None = None) -> dict[Simulation, int]:
    """Importe des fichiers DRIAS ; renvoie le nombre de points écrits par simulation."""
    fichiers = [decrire(c, modele, scenario) for c in chemins]
    resultat = {}
    for sim, fs in regrouper(fichiers).items():
        manquantes = set(PREFIXES.values()) - {f.colonne for f in fs}
        if manquantes:
            log.warning("%s %s : variables absentes %s (comptées manquantes dans le bilan)",
                        sim.modele, sim.scenario, sorted(manquantes))
        bornes = [_annees(f) for f in fs]
        a0, a1 = min(b[0] for b in bornes), max(b[1] for b in bornes)
        masque, points, cal, hors_calendrier = None, {}, "standard", set()
        sans_coord: set[int] = set()
        for debut in range(a0, a1 + 1, bloc_annees):
            fin = min(debut + bloc_annees - 1, a1)
            colonnes: dict[str, pd.DataFrame] = {}
            lat = lon = None
            for f in fs:
                if masque is None:                                     # 1er passage : mailles de la zone
                    with _ouvrir(f.chemin) as ds:
                        _, la, lo = _coordonnees(ds, f.variable)
                    masque = np.ones(la.size, bool) if zone is None else (
                        (la >= zone["sud"]) & (la <= zone["nord"]) & (lo >= zone["ouest"]) & (lo <= zone["est"]))
                bloc = _lire_bloc(f, debut, fin, masque)
                if bloc is None:
                    continue
                valeurs, temps, la, lo = bloc
                if lat is None:
                    lat, lon = la, lo
                elif not (np.allclose(lat, la, equal_nan=True) and np.allclose(lon, lo, equal_nan=True)):   # mailles hors France : NaN
                    raise ErreurDrias(f"{f.chemin.name} : grille différente des autres fichiers de {sim.modele}")
                cal = calendrier(temps[:1])
                dates = dates_reelles(temps)
                hors_calendrier |= set(pd.Series(temps[dates.isna().values]).astype(str).str[:10])
                df = pd.DataFrame(valeurs[dates.notna().values], index=dates[dates.notna()].dt.date.values)
                colonnes[f.colonne] = pd.concat([colonnes[f.colonne], df]) if f.colonne in colonnes else df
            if not colonnes:
                continue
            # historique et RCP peuvent se chevaucher d'un jour : on garde la première valeur lue
            colonnes = {c: d[~d.index.duplicated(keep="first")] for c, d in colonnes.items()}
            for k in range(len(lat)):
                serie = pd.DataFrame({c: d[k] for c, d in colonnes.items()})
                if serie.isna().all().all():                           # maille hors France (mer, étranger)
                    continue
                if not (np.isfinite(lat[k]) and np.isfinite(lon[k])):  # valeurs sans coordonnées (vu en France
                    sans_coord.add(k)                                  # entière : ~20 mailles côtières) : écartée
                    continue
                serie = serie.reindex(columns=qualite.VARIABLES).rename_axis("date").reset_index()
                pid = id_point(float(lat[k]), float(lon[k]))
                points[pid] = (float(lat[k]), float(lon[k]))
                stockage.ecrire_serie(sim, pid, serie)
            log.info("%s %s : années %d-%d importées", sim.modele, sim.scenario, debut, fin)
        if sans_coord:
            log.warning("%s %s : %d mailles avec valeurs mais sans latitude/longitude, écartées",
                        sim.modele, sim.scenario, len(sans_coord))
        stockage.enregistrer_points(SOURCE, pd.DataFrame(
            [{"id_point": k, "lat": v[0], "lon": v[1]} for k, v in points.items()]))
        stockage.ecrire_meta(sim, {
            "calendrier": cal, "fichiers": sorted(f.chemin.name for f in fs), "zone": zone,
            f"jours_hors_calendrier_{a0}_{a1}": len(hors_calendrier),
            "mailles_sans_coordonnees": len(sans_coord),
            f"import_{a0}_{a1}": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        resultat[sim] = len(points)
    return resultat
