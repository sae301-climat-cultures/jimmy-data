"""Calculateur de RÉFÉRENCE du moteur phénologique (T20).

Il applique à la lettre `docs/conception/noteConception.md` (§4 à §6) et les conventions de `README.md`.
Il sert à deux choses :
  1. vérifier que les résultats attendus écrits à la main (`attendus.json`) sont cohérents avec la spec ;
  2. servir de témoin au vrai moteur (`flora.calcul`, plan 4) : mêmes séries, mêmes résultats.

Ce n'est PAS le moteur. Bibliothèque standard seulement, aucune dépendance. Les comparaisons de seuils
utilisent des fractions exactes (pas de flottants) pour que les bornes (« exactement +25 % ») soient sans ambiguïté.
"""
from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

ICI = Path(__file__).parent


# --------------------------------------------------------------------------- lecture
def charger_culture(fichier: str = "culture_test.json") -> dict:
    return json.loads((ICI / fichier).read_text(encoding="utf-8"))


def lire_serie(chemin: Path) -> dict[date, dict]:
    """Série E1 (contrat §3) : champ vide = valeur absente (None)."""
    out = {}
    with open(chemin, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            out[date.fromisoformat(r["date"])] = {
                v: (float(r[v]) if r[v] != "" else None) for v in ("t_min", "t_max", "t_moy", "precip")}
    return out


# --------------------------------------------------------------------------- degrés-jours
def degres_jours(t_min, t_max, t_moy, t_base, t_plafond, methode) -> float:
    """Trois méthodes, selon la source des dj_passage (dim_culture.methode_dj, une par culture) :
    SIMPLE   : max(0, t_moy - t_base)
    PLAFOND  : max(0, min(t_moy, t_plafond) - t_base)            (blé : température MOYENNE plafonnée)
    MIN_MAX  : max(0, (t_min + min(t_max, t_plafond)) / 2 - t_base)   (maïs, ARVALIS / Lorgeou)
    Sans t_plafond, PLAFOND et MIN_MAX retombent sur t_moy et (t_min + t_max) / 2."""
    if methode == "MIN_MAX":
        plafond = t_max if t_plafond is None else min(t_max, t_plafond)
        return max(0.0, (t_min + plafond) / 2 - t_base)
    if methode == "PLAFOND":
        return max(0.0, (t_moy if t_plafond is None else min(t_moy, t_plafond)) - t_base)
    return max(0.0, t_moy - t_base)


# --------------------------------------------------------------------------- niveau d'une règle
def niveau(agregat, seuil, sens, eliminatoire, params, type_marge="RELATIVE", marges=None) -> str:
    """Note §5.1. Bornes : RISQUE inclut -marge_risque et +25 %, CRITIQUE inclut +50 % ; LETAL strictement au-delà,
    règle éliminatoire seulement (sinon CRITIQUE).

    RELATIVE : e = (A - S) / S en « maximum toléré », (S - A) / S en « minimum requis ».
    ABSOLUE  : MÊME règle sans la division par S, e en unités de l'agrégat (jours, °C, mm). OK si e < -m_risque,
    RISQUE si e <= m_critique, CRITIQUE si e <= m_letal (ou si la règle n'est pas éliminatoire), LETAL au-delà.
    C'est la formule déjà écrite par l'auteur du référentiel (test_preparer_referentiel.py). Elle donne les mêmes
    niveaux que RELATIVE quand m = marge relative x S. Défaut connu : S = 0 et A = 0 donnent e = 0, donc RISQUE ;
    on utilise donc seuil_stade = 0,5 pour « zéro jour toléré » et S = 0 est à éviter."""
    a, s = Fraction(str(agregat)), Fraction(str(seuil))
    if type_marge == "ABSOLUE":
        m_r, m_c, m_l = (Fraction(str(m)) for m in marges)
        e = a - s if sens == "max_tolere" else s - a
        if e < -m_r:
            return "OK"
        if e <= m_c:
            return "RISQUE"
        if e <= m_l or not eliminatoire:
            return "CRITIQUE"
        return "LETAL"
    e = (a - s) / s if sens == "max_tolere" else (s - a) / s
    m_r, m_c, m_l = (Fraction(params[k]) for k in ("marge_rel_risque", "marge_rel_critique", "marge_rel_letal"))
    if e < -m_r:
        return "OK"
    if e <= m_c:
        return "RISQUE"
    if e <= m_l or not eliminatoire:
        return "CRITIQUE"
    return "LETAL"


def statut_completude(taux, params) -> str:
    if taux >= Fraction(params["stade_calculable_min"]):
        return "CALCULABLE"
    if taux >= Fraction(params["stade_reserve_min"]):
        return "AVEC_RESERVE"
    return "INSUFFISANT"


# --------------------------------------------------------------------------- un cycle
def _agreger(regle, fenetre):
    """Agrège la règle sur les jours du stade. Jours absents : ignorés, jamais extrapolés."""
    v = regle["variable"]
    valeurs = [j[v] for j in fenetre if j[v] is not None]
    if regle["agregat"] == "cumul":
        return sum(valeurs)
    seuil = regle["seuil_jour"]
    test = {"<": lambda x: x < seuil, "<=": lambda x: x <= seuil,
            ">": lambda x: x > seuil, ">=": lambda x: x >= seuil}[regle["comparateur"]]
    if regle["agregat"] == "nb_jours":
        return sum(1 for x in valeurs if test(x))
    plus_long = courant = 0                      # max_consecutifs
    for j in fenetre:
        courant = courant + 1 if (j[v] is not None and test(j[v])) else 0
        plus_long = max(plus_long, courant)
    return plus_long


def simuler_cycle(serie: dict, culture: dict, date_semis: date, params: dict | None = None,
                  poids: dict | None = None) -> dict:
    """Déroule un cycle. Convention : le jour du semis n'accumule rien ; le premier jour compté est le lendemain.
    Le jour qui atteint `dj_passage` appartient au stade qu'il clôt ; aucun surplus n'est reporté (cf. README)."""
    params = params or culture["params"]
    poids = poids or {}
    pen = {"OK": Fraction(0), "RISQUE": Fraction(params["penalite_risque"]),
           "CRITIQUE": Fraction(params["penalite_critique"])}
    stades = sorted(culture["stades"], key=lambda s: s["ordre"])
    res = {"issue": None, "score": None, "stade_bloquant": None, "recolte": None, "niveaux": {}, "agregats": {},
           "completude": {}, "n_anomalies": 0, "stades": {}}
    facteur = Fraction(1)

    i_stade, cumul, fenetre, debut = 0, 0.0, [], None
    jour = date_semis
    # décision A5 (04/12/2026) : seule limite, duree_limite_cycle jours après le semis (365 par défaut)
    for _ in range(int(params.get("duree_limite_cycle", 365))):
        jour += timedelta(days=1)
        j = dict(serie.get(jour, {"t_min": None, "t_max": None, "t_moy": None, "precip": None}))
        # §6 : t_min > t_max est incohérent -> t_min, t_max et t_moy du jour sont MANQUANTES (anomalie comptée)
        if j["t_min"] is not None and j["t_max"] is not None and j["t_min"] > j["t_max"]:
            j["t_min"] = j["t_max"] = j["t_moy"] = None
            res["n_anomalies"] += 1
        # A7 (décision du 04/12/2026, contrat §8) : sans t_min ou sans t_max, le jour est manquant pour TOUTES les
        # variables ; t_moy n'est jamais utilisée seule. Ce n'est pas une anomalie.
        elif j["t_min"] is None or j["t_max"] is None:
            j = {"t_min": None, "t_max": None, "t_moy": None, "precip": None}
        # §6 : t_moy absente ou hors [t_min ; t_max] -> (t_min + t_max) / 2, et on compte l'anomalie
        if j["t_min"] is not None and j["t_max"] is not None:
            if j["t_moy"] is None or not (j["t_min"] <= j["t_moy"] <= j["t_max"]):
                j["t_moy"] = (j["t_min"] + j["t_max"]) / 2
                res["n_anomalies"] += 1
        if debut is None:
            debut = jour
        fenetre.append(j)
        # A11 : un jour sans la température nécessaire n'apporte AUCUN degré-jour (pas d'extrapolation)
        requis = (j["t_min"], j["t_max"]) if culture["methode_dj"] == "MIN_MAX" else (j["t_moy"],)
        if None not in requis:
            cumul += degres_jours(j["t_min"], j["t_max"], j["t_moy"], culture["t_base"], culture["t_plafond"],
                                  culture["methode_dj"])
        st = stades[i_stade]
        if cumul < st["dj_passage"]:
            continue

        # --- le stade se clôt : on évalue ses règles
        res["stades"][st["nom"]] = (debut.isoformat(), jour.isoformat())
        for r in (r for r in culture["regles"] if r["stade"] == st["ordre"]):
            present = sum(1 for x in fenetre if x[r["variable"]] is not None)
            taux = Fraction(100 * present, len(fenetre))
            statut = statut_completude(taux, params)
            res["completude"][r["code"]] = (float(taux), statut)
            if statut == "INSUFFISANT":
                res.update(issue="NON_EVALUABLE", score=None)
                return res
            a = _agreger(r, fenetre)
            n = niveau(a, r["seuil_stade"], r["sens"], r["eliminatoire"], params,
                       r.get("type_marge", "RELATIVE"), (r.get("m_risque"), r.get("m_critique"), r.get("m_letal")))
            res["agregats"][r["code"]], res["niveaux"][r["code"]] = a, n
            if n == "LETAL":
                res.update(issue="LETAL", score=0.0, stade_bloquant=st["nom"], recolte=None)
                return res
            w = Fraction(str(poids.get(r["famille"], 1)))
            facteur *= 1 - min(Fraction(1), w * pen[n])
        i_stade += 1
        cumul, fenetre, debut = 0.0, [], None
        if i_stade == len(stades):
            res["recolte"] = jour.isoformat()
            break
    else:
        # non bouclé (décision A5) : pas de maturité après duree_limite_cycle jours ; échec, score 0
        res.update(issue="NON_BOUCLE", score=0.0, stade_bloquant=stades[i_stade]["nom"], recolte=None)
        return res

    res["score"] = round(float(100 * facteur), 1)
    ordre = ["OK", "RISQUE", "CRITIQUE"]
    res["issue"] = max(res["niveaux"].values(), key=ordre.index)
    return res


# --------------------------------------------------------------------------- période : fenêtre et verdict
def fenetre_semis(scores: list[tuple[int, float | None]], tolerance) -> dict:
    """Note §5.3 : plus grand bloc de dates CONTIGUËS (dans la liste des dates testées) dont le score est
    >= meilleur score - tolérance. À longueur égale, le bloc qui contient le meilleur score ; sinon le premier."""
    valides = [s for _, s in scores if s is not None]
    meilleur = max(valides)
    seuil = Fraction(str(meilleur)) - Fraction(str(tolerance))
    blocs, courant = [], []
    for d, s in scores:
        if s is not None and Fraction(str(s)) >= seuil:
            courant.append((d, s))
        else:
            if courant:
                blocs.append(courant)
            courant = []
    if courant:
        blocs.append(courant)
    blocs.sort(key=lambda b: (-len(b), -(max(s for _, s in b) == meilleur)))
    b = blocs[0]
    return {"debut": b[0][0], "fin": b[-1][0], "date_semis_max": next(d for d, s in b if s == meilleur),
            "meilleur_score": meilleur}


def verdict_simulation(meilleur_score, part_evaluable, params, completude_horizon=100) -> str:
    """Note §5.3. NON_EVALUABLE si : la complétude de la simulation sur l'horizon est sous `horizon_vote_min`
    (décision D2 : une simulation trop incomplète sur un horizon ne vote pas pour cet horizon) ; ou moins de
    70 % de cycles évaluables. Sinon 80 / 50 sur le meilleur score."""
    if Fraction(str(completude_horizon)) < Fraction(params["horizon_vote_min"]):
        return "NON_EVALUABLE"
    if Fraction(str(part_evaluable)) < Fraction(params["evaluable_min_pct"]):
        return "NON_EVALUABLE"
    s = Fraction(str(meilleur_score))
    if s >= Fraction(params["verdict_viable_min"]):
        return "VIABLE"
    if s >= Fraction(params["verdict_risque_min"]):
        return "A_RISQUE"
    return "NON_VIABLE"
