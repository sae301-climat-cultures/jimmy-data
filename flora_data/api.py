"""API HTTP de FLORA-Data (architecture.md §3.4).

GET /sante                         état du service
GET /simulations                   simulations disponibles (source × modèle × scénario)
GET /points?source=NEX_GDDP        points de grille d'une source
GET /series?source=&modele=&scenario=&id_point=&debut=&fin=[&format=csv|json]
                                   série au format E1 (contratInterface.md §3)
GET /bilans?source=&modele=&scenario=[&id_point=][&periode=][&format=csv|json]
                                   bilan de complétude E3 (contratInterface.md §5)
GET /evaluation, GET /cycle        réservés au moteur phénologique (501 tant qu'il n'existe pas)

Sécurité : paramètres validés contre le catalogue du stockage (aucun chemin construit à partir
d'une saisie), dates ISO bornées, limite de débit par adresse IP, lecture seule.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from datetime import date

from flask import Flask, Response, jsonify, request

from flora_data.qualite import COLONNES_E3
from flora_data.stockage import Simulation, Stockage

DEBIT_PAR_MINUTE = int(os.environ.get("FLORA_DATA_DEBIT", "120"))
ANNEES_MAX = 151                                           # 1950-2100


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


def creer_app(stockage: Stockage | None = None, debit_par_minute: int = DEBIT_PAR_MINUTE) -> Flask:
    app = Flask(__name__)
    sto = stockage or Stockage()
    limite = LimiteDebit(debit_par_minute)

    def erreur(code: int, message: str):
        return jsonify({"erreur": message}), code

    @app.before_request
    def controler_debit():
        if not limite.autoriser(request.remote_addr or "inconnu"):
            return erreur(429, "Trop de requêtes, réessayez dans une minute.")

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
            return erreur(404, "Pas encore de bilan : lancer python -m flora_data.outils.bilan.")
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

    @app.get("/evaluation")
    @app.get("/cycle")
    def a_venir():
        return erreur(501, "Disponible quand le moteur phénologique sera intégré.")

    return app


app = creer_app()      # point d'entrée gunicorn : flora_data.api:app
