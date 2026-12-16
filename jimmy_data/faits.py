"""Lecture des résultats précalculés (faits) servis par la route /faits de l'API.

Deux rangements possibles, avec les mêmes colonnes et les mêmes filtres :
- FaitsFichiers : les CSV écrits par precalcul.py, sous <JIMMY_DATA_DIR>/export/precalcul/
      <source>/<scenario>/<table>/<modele>.csv      (séparateur ;)
  C'est le rangement actuel.
- FaitsEnBase : une base SQL qui contient une table par type de fait, avec les colonnes des CSV
  plus `source` et `scenario`. Elle sert quand les précalculs seront chargés en base
  (projet complet). Toute connexion DB-API convient (psycopg pour PostgreSQL, sqlite3 dans les tests).

Le choix se fait par la variable JIMMY_DATA_FAITS : « fichiers » (par défaut) ou « base »
(avec JIMMY_DATA_FAITS_DSN, la chaîne de connexion PostgreSQL).

Les valeurs sont rendues comme du texte, sans conversion : la route renvoie exactement ce que le
précalcul a écrit, ce qui permet de vérifier qu'un chargement est fidèle.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

# Liste blanche : aucun nom de table ou de fichier n'est construit à partir d'une saisie libre.
TABLES = ("fact_indicateur", "fact_semis", "fact_stade", "fact_resume_climat", "completude")
_IDENT = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


class FaitsIndisponibles(Exception):
    """Simulation ou table absente du rangement."""


def _ident(valeur: str) -> str:
    if not _IDENT.match(valeur or "") or valeur in {".", ".."}:
        raise ValueError(f"Identifiant invalide : {valeur!r}")
    return valeur


def _filtrer(df: pd.DataFrame, points, culture, horizon) -> pd.DataFrame:
    if points is not None:
        df = df[df["id_point"].isin(set(points))]
    if culture is not None and "culture" in df:
        df = df[df["culture"] == culture]
    if horizon is not None and "horizon" in df:
        df = df[df["horizon"] == horizon]
    return df.reset_index(drop=True)


class FaitsFichiers:
    def __init__(self, racine: str | os.PathLike):
        self.racine = Path(racine)

    def disponibles(self) -> list[dict]:
        """Une entrée par simulation précalculée : source, scénario, tables, modèles."""
        sortie = []
        if not self.racine.exists():
            return sortie
        for s in sorted(p for p in self.racine.iterdir() if p.is_dir()):
            for sc in sorted(p for p in s.iterdir() if p.is_dir()):
                tables = [t for t in TABLES if (sc / t).is_dir()]
                modeles = sorted({f.stem for t in tables for f in (sc / t).glob("*.csv")})
                if tables:
                    sortie.append({"source": s.name, "scenario": sc.name, "tables": tables, "modeles": modeles})
        return sortie

    def lire(self, table: str, source: str, scenario: str, modeles: Iterable[str] | None = None,
             points: Iterable[str] | None = None, culture: str | None = None,
             horizon: str | None = None) -> pd.DataFrame:
        if table not in TABLES:
            raise ValueError(f"Table inconnue : {table!r}")
        dossier = self.racine / _ident(source) / _ident(scenario) / table
        if not dossier.is_dir():
            raise FaitsIndisponibles(f"Pas de {table} pour {source} {scenario}.")
        fichiers = sorted(dossier.glob("*.csv"))
        if modeles is not None:
            voulus = {_ident(m) for m in modeles}
            fichiers = [f for f in fichiers if f.stem in voulus]
            if len(fichiers) != len(voulus):
                raise FaitsIndisponibles("Modèle sans précalcul pour cette simulation.")
        morceaux = [_filtrer(pd.read_csv(f, sep=";", dtype=str, keep_default_na=False, engine="pyarrow"),
                             points, culture, horizon) for f in fichiers]
        if not morceaux:
            raise FaitsIndisponibles(f"Pas de {table} pour {source} {scenario}.")
        return pd.concat(morceaux, ignore_index=True)


class FaitsEnBase:
    """Même interface, lue dans une base SQL (projet complet).

    Une table par type de fait (noms de TABLES), dans le schéma donné, avec les colonnes des CSV
    plus `source` et `scenario`. Seules des valeurs liées sont envoyées : jamais de texte saisi
    collé dans la requête (le nom de table vient de la liste blanche).
    """

    def __init__(self, connecter: Callable, schema: str = "precalcul", style: str = "format"):
        self.connecter = connecter
        self.schema = _ident(schema) if schema else ""
        self.marque = "?" if style == "qmark" else "%s"

    def _requete(self, sql: str, params: list) -> pd.DataFrame:
        con = self.connecter()
        try:
            cur = con.cursor()
            cur.execute(sql, params)
            colonnes = [c[0] for c in cur.description]
            lignes = cur.fetchall()
        finally:
            con.close()
        df = pd.DataFrame(lignes, columns=colonnes)
        return df.astype(object).where(df.notna(), "").astype(str)

    def _nom(self, table: str) -> str:
        return f"{self.schema}.{table}" if self.schema else table

    def disponibles(self) -> list[dict]:
        sims: dict[tuple, dict] = {}
        for table in TABLES:
            try:
                df = self._requete(f"SELECT DISTINCT source, scenario, modele FROM {self._nom(table)}", [])
            except Exception:                       # table pas encore créée
                continue
            for r in df.itertuples():
                e = sims.setdefault((r.source, r.scenario), {"source": r.source, "scenario": r.scenario,
                                                             "tables": [], "modeles": set()})
                if table not in e["tables"]:
                    e["tables"].append(table)
                e["modeles"].add(r.modele)
        return [{**e, "modeles": sorted(e["modeles"])} for _, e in sorted(sims.items())]

    def lire(self, table: str, source: str, scenario: str, modeles=None, points=None,
             culture=None, horizon=None) -> pd.DataFrame:
        if table not in TABLES:
            raise ValueError(f"Table inconnue : {table!r}")
        m = self.marque
        conditions, params = [f"source = {m}", f"scenario = {m}"], [source, scenario]
        for colonne, valeurs in (("modele", modeles), ("id_point", points)):
            if valeurs is not None:
                valeurs = list(valeurs)
                if not valeurs:
                    return pd.DataFrame()
                conditions.append(f"{colonne} IN ({', '.join([m] * len(valeurs))})")
                params += valeurs
        if culture is not None and table != "fact_resume_climat":
            conditions.append(f"culture = {m}"); params.append(culture)
        if horizon is not None:
            conditions.append(f"horizon = {m}"); params.append(horizon)
        df = self._requete(f"SELECT * FROM {self._nom(table)} WHERE {' AND '.join(conditions)}", params)
        if df.empty:
            raise FaitsIndisponibles(f"Pas de {table} pour {source} {scenario}.")
        return df.drop(columns=["source", "scenario"])


def faits_depuis_environnement(racine_donnees: str | os.PathLike):
    """Choisit le rangement des faits selon JIMMY_DATA_FAITS (fichiers par défaut)."""
    mode = os.environ.get("JIMMY_DATA_FAITS", "fichiers")
    if mode == "base":
        dsn = os.environ.get("JIMMY_DATA_FAITS_DSN")
        if not dsn:
            raise RuntimeError("JIMMY_DATA_FAITS=base demande JIMMY_DATA_FAITS_DSN.")
        import psycopg                              # installé seulement quand la base existe

        return FaitsEnBase(lambda: psycopg.connect(dsn), os.environ.get("JIMMY_DATA_FAITS_SCHEMA", "precalcul"))
    return FaitsFichiers(Path(racine_donnees) / "export" / "precalcul")
