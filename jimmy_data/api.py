"""API HTTP de Jimmy-Data, ex-FLORA-Data (architecture.md §3.4).

GET /sante                         état du service
GET /simulations                   simulations disponibles (source × modèle × scénario)
GET /points?source=NEX_GDDP        points de grille d'une source
GET /series?source=&modele=&scenario=&id_point=&debut=&fin=[&format=csv|json]
                                   série au format E1 (contratInterface.md §3)
GET /bilans?source=&modele=&scenario=[&id_point=][&periode=][&format=csv|json]
                                   bilan de complétude E3 (contratInterface.md §5)
GET /communes?source=[&departement=][&format=csv|json]
                                   rattachement commune → point (E2)
GET /v1/climate?latitude=&longitude=&start_date=&end_date=&models=&daily=[&source=][&scenario=]
                                   mêmes paramètres et même réponse que l'API Climate d'Open-Meteo,
                                   servis depuis nos séries (climat_v1.py)
GET /faits                         simulations précalculées disponibles
GET /faits/<table>?source=&scenario=&(departement=|id_point=)[&modele=][&culture=][&horizon=][&format=]
                                   résultats précalculés (faits.py : fichiers CSV, ou base plus tard)
GET /evaluation, GET /cycle        réservés au moteur phénologique (501 tant qu'il n'existe pas)

Sécurité : paramètres validés contre le catalogue du stockage (aucun chemin construit à partir
d'une saisie), dates ISO bornées, limite de débit par adresse IP, lecture seule. Si JIMMY_DATA_CLE
est définie, toutes les routes sauf /sante demandent la clé (en-tête X-Cle-API, ou paramètre
apikey comme chez Open-Meteo).
"""
from __future__ import annotations

import hmac
import os
import re
import threading
import time
from collections import defaultdict, deque
from datetime import date

import pandas as pd
from flask import Flask, Response, jsonify, request

from jimmy_data import climat_v1
from jimmy_data.faits import TABLES, FaitsIndisponibles, faits_depuis_environnement
from jimmy_data.qualite import COLONNES_E3
from jimmy_data.stockage import Simulation, Stockage

DEBIT_PAR_MINUTE = int(os.environ.get("JIMMY_DATA_DEBIT", "120"))
ANNEES_MAX = 151                                           # 1950-2100
_DEPARTEMENT = re.compile(r"^(\d{2,3}|2A|2B)$")
_LISTE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}(,[A-Za-z0-9_.\-]{1,64}){0,999}$")


class LimiteDebit:
    """Fenêtre glissante d'une minute par adresse IP (mémoire du processus)."""
    def __init__(self, par_minute: int):
        self.par_minute = par_minute
        self.appels: dict[str, deque] = defaultdict(deque)
        self.verrou = threading.Lock()

    def autoriser(self, cle: str) -> bool:
        maintenant = time.monotonic()
        with self.verrou:
            q = self.appels[cle]
            while q and maintenant - q[0] > 60:
                q.popleft()
            if len(q) >= self.par_minute:
                return False
            q.append(maintenant)
            return True


def _enregistrements(df) -> list[dict]:
    """Lignes JSON : une valeur manquante devient null (NaN n'est pas du JSON valide)."""
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


def _csv(df, nom: str, decimales: str | None = None) -> Response:
    texte = df.to_csv(sep=";", index=False, float_format=decimales, na_rep="", lineterminator="\n")
    return Response(texte, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"', "X-Lignes": str(len(df))})


def creer_app(stockage: Stockage | None = None, debit_par_minute: int = DEBIT_PAR_MINUTE,
              faits=None, cle: str | None = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    sto = stockage or Stockage()
    limite = LimiteDebit(debit_par_minute)
    fts = faits or faits_depuis_environnement(sto.racine)
    cle = cle if cle is not None else os.environ.get("JIMMY_DATA_CLE", "")
    caches: dict = {}

    def erreur(code: int, message: str):
        return jsonify({"erreur": message}), code

    @app.before_request
    def controler_debit():
        if not limite.autoriser(request.remote_addr or "inconnu"):
            return erreur(429, "Trop de requêtes, réessayez dans une minute.")
        if cle and request.path != "/sante":
            donnee = request.headers.get("X-Cle-API") or request.args.get("apikey") or ""
            if not hmac.compare_digest(donnee.encode(), cle.encode()):
                return erreur(401, "Clé d'accès absente ou invalide.")

    def communes_de(source: str):
        """Rattachement commune → point de la source (reference/<source>/france/commune_point.csv)."""
        if source not in caches:
            ref = sto.racine / "reference" / source
            chemin = next((c for c in (ref / "france" / "commune_point.csv", ref / "commune_point.csv")
                           if c.exists()), None)
            caches[source] = (pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)
                              if chemin else None)
        return caches[source]

    def points_avec_series(sim: Simulation):
        cle_cache = ("points", sim)
        if cle_cache not in caches:
            pts = sto.points(sim.source)
            caches[cle_cache] = pts[pts["id_point"].isin(set(sto.points_de(sim)))].reset_index(drop=True)
        return caches[cle_cache]

    @app.get("/sante")
    def sante():
        return jsonify({"statut": "ok", "simulations": len(sto.simulations())})

    @app.get("/simulations")
    def simulations():
        return jsonify([s.__dict__ for s in sto.simulations()])

    @app.get("/points")
    def points():
        source = request.args.get("source", "")
        if source not in {s.source for s in sto.simulations()}:
            return erreur(404, "Source inconnue.")
        return jsonify(_enregistrements(sto.points(source)))

    @app.get("/series")
    def series():
        a = request.args
        sim = Simulation(a.get("source", ""), a.get("modele", ""), a.get("scenario", ""))
        if sim not in set(sto.simulations()):                 # liste blanche : le catalogue réel
            return erreur(404, "Simulation inconnue.")
        id_point = a.get("id_point", "")
        if id_point not in set(sto.points(sim.source)["id_point"]):
            return erreur(404, "Point inconnu pour cette source.")
        try:
            debut = date.fromisoformat(a["debut"]) if a.get("debut") else None
            fin = date.fromisoformat(a["fin"]) if a.get("fin") else None
        except ValueError:
            return erreur(400, "Dates attendues au format AAAA-MM-JJ.")
        if debut and fin and (fin < debut or fin.year - debut.year >= ANNEES_MAX):
            return erreur(400, "Plage de dates invalide.")
        try:
            df = sto.serie_e1(sim, id_point, debut, fin)
        except FileNotFoundError:
            return erreur(404, "Pas de série pour ce point dans cette simulation.")

        if a.get("format", "csv") == "json":
            df["date"] = df["date"].astype(str)
            return jsonify(_enregistrements(df))
        # CSV au format E1 : séparateur ;, décimale ., valeur absente = champ vide
        csv = df.to_csv(sep=";", index=False, float_format="%.2f", na_rep="", lineterminator="\n")
        nom = f"serie_{id_point}_{sim.modele}_{sim.scenario}.csv"
        return Response(csv, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{nom}"'})

    @app.get("/bilans")
    def bilans():
        a = request.args
        sim = Simulation(a.get("source", ""), a.get("modele", ""), a.get("scenario", ""))
        if sim not in set(sto.simulations()):
            return erreur(404, "Simulation inconnue.")
        df = sto.bilans(sim)
        if df.empty:
            return erreur(404, "Pas encore de bilan : lancer python -m jimmy_data.outils.bilan.")
        if a.get("id_point"):
            df = df[df["id_point"] == a["id_point"]]
        if a.get("periode"):
            df = df[df["periode"] == a["periode"]]
        df = df[COLONNES_E3]
        if a.get("format", "csv") == "json":
            return jsonify(_enregistrements(df))
        csv = df.to_csv(sep=";", index=False, float_format="%.1f", na_rep="", lineterminator="\n")
        nom = f"bilan_{sim.source}_{sim.modele}_{sim.scenario}.csv"
        return Response(csv, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{nom}"'})

    @app.get("/communes")
    def communes():
        a = request.args
        source = a.get("source", "")
        if source not in {s.source for s in sto.simulations()}:
            return erreur(404, "Source inconnue.")
        df = communes_de(source)
        if df is None:
            return erreur(404, "Pas de rattachement des communes pour cette source.")
        if a.get("departement"):
            if not _DEPARTEMENT.match(a["departement"]):
                return erreur(400, "Département attendu : 77, 2A, 971…")
            df = df[df["code_dept"] == a["departement"]]
        if a.get("format", "csv") == "json":
            return jsonify(df.to_dict(orient="records"))
        return _csv(df, f"communes_{source}.csv")

    @app.get("/v1/climate")
    def climat():
        return climat_v1.repondre(request.args, sto, points_avec_series)

    @app.get("/faits")
    def faits_disponibles():
        return jsonify(fts.disponibles())

    @app.get("/faits/<table>")
    def faits(table: str):
        if table not in TABLES:
            return erreur(404, f"Table inconnue. Tables : {', '.join(TABLES)}.")
        a = request.args
        source, scenario = a.get("source", ""), a.get("scenario", "")
        if not source or not scenario:
            return erreur(400, "Paramètres source et scenario obligatoires.")
        points: set[str] = set()
        if a.get("departement"):
            if not _DEPARTEMENT.match(a["departement"]):
                return erreur(400, "Département attendu : 77, 2A, 971…")
            ref = communes_de(source)
            if ref is None:
                return erreur(404, "Pas de rattachement des communes pour cette source.")
            points |= set(ref.loc[ref["code_dept"] == a["departement"], "id_point"])
        if a.get("id_point"):
            if not _LISTE.match(a["id_point"]):
                return erreur(400, "id_point : identifiants séparés par des virgules.")
            points |= set(a["id_point"].split(","))
        if not a.get("departement") and not a.get("id_point"):
            return erreur(400, "Préciser departement ou id_point (une réponse France entière serait trop lourde).")
        modeles = None
        if a.get("modele"):
            if not _LISTE.match(a["modele"]):
                return erreur(400, "modele : noms séparés par des virgules.")
            modeles = a["modele"].split(",")
        try:
            df = fts.lire(table, source, scenario, modeles=modeles, points=points,
                          culture=a.get("culture"), horizon=a.get("horizon"))
        except FaitsIndisponibles as e:
            return erreur(404, str(e))
        except ValueError as e:
            return erreur(400, str(e))
        if a.get("format", "csv") == "json":
            return jsonify(df.to_dict(orient="records"))
        return _csv(df, f"{table}_{source}_{scenario}.csv")

    @app.get("/evaluation")
    @app.get("/cycle")
    def a_venir():
        return erreur(501, "Disponible quand le moteur phénologique sera intégré.")

    return app


app = creer_app()      # point d'entrée gunicorn : jimmy_data.api:app
