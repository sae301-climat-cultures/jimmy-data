"""Précalcul des faits (option (a) de l'énoncé, décisions C11, C12, D16 du 04/12/2026).

Pour chaque série (point x modèle) d'une source, chaque culture du référentiel candidat et chaque période :
simule tous les cycles (dates de semis x campagnes) avec `jimmy_data.moteur`, puis écrit les lignes de
fact_indicateur, fact_semis, fact_stade, completude et fact_resume_climat (contratInterface §7, noteConception §5.3).

Les CSV portent des CLÉS NATURELLES (id_point, nom de culture, libellé de période, code du modèle, ordre du stade,
code de règle) : `sql/20_charger_faits.sql` (dépôt application) les traduit en identifiants au chargement.

    python -m jimmy_data.precalcul --donnees F:/jimmy-data --sortie F:/jimmy-data/export/precalcul --processus 14
    python -m jimmy_data.precalcul --points P_48.54_2.66 --modeles MRI_AGCM3_2_S      # un seul point, pour tester

Conventions (à relire par DATA) :
- campagne N : semis l'année N (cultures de printemps) ou N-1 (blé d'hiver) ; une période a..b prend les
  campagnes a..b ;
- n_letal compte les cycles LETAL et NON_BOUCLE (échec, score 0) ; n_non_evaluable les autres ;
- stade et règle « bloquants » d'un cycle : la cause de sa mort, sinon la règle au pire niveau (la première dans
  l'ordre du référentiel) ; aucun si tout est OK ;
- dates moyennes (début, fin de stade, récolte) : jour de l'année moyen, en moyenne circulaire (une récolte
  du 30/12 et une du 03/01 donnent le 01/01) ;
- résumé climatique : moyennes annuelles sur les années civiles de la période ; jours de gel t_min < 0 et jours
  chauds t_max > 25 (indicateurs DRIAS « TNFD » et « SD »), cumul de pluie.
"""
from __future__ import annotations

import argparse
import csv
import logging
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from jimmy_data import moteur
from jimmy_data.outils import preparer_referentiel as pr
from jimmy_data.outils._commun import DONNEES, configurer_logs

log = logging.getLogger(__name__)

# Périodes précalculées (décision C12) : (libellé, première et dernière campagne)
PERIODES = [("2011-2020", 2011, 2020), ("2021-2030", 2021, 2030), ("2031-2040", 2031, 2040),
            ("2041-2050", 2041, 2050), ("1991-2020", 1991, 2020), ("2021-2050", 2021, 2050)]
PARAMS = {"marge_rel_risque": "0.10", "marge_rel_critique": "0.25", "marge_rel_letal": "0.50",
          "penalite_risque": "0.30", "penalite_critique": "0.70", "pas_semis": "7", "tolerance_fenetre": "10",
          "verdict_viable_min": "80", "verdict_risque_min": "50", "evaluable_min_pct": "70",
          "stade_calculable_min": "93", "stade_reserve_min": "86", "horizon_vote_min": "93",
          "duree_limite_cycle": "365"}        # = sql/02_donnees_reference.sql (param_calcul)
TABLES = {
    "fact_indicateur": ["id_point", "culture", "horizon", "modele", "debut_fenetre_semis", "fin_fenetre_semis",
                        "date_semis_max", "score_max", "proba_reussite_max", "nb_annees_periode",
                        "n_cycles_evaluables", "stade_bloquant", "freq_stade_bloquant", "stade_regle_bloquante",
                        "regle_bloquante",
                        "recolte_moyenne", "verdict", "completude"],
    "fact_semis": ["id_point", "culture", "horizon", "modele", "jour_semis", "score", "proba_reussite", "n_ok",
                   "n_risque", "n_critique", "n_letal", "n_non_evaluable", "stade_bloquant", "stade_regle_bloquante",
                   "regle_bloquante",
                   "recolte_moyenne"],
    "fact_stade": ["id_point", "culture", "horizon", "modele", "jour_semis", "stade", "n_atteint", "n_ok",
                   "n_risque", "n_critique", "n_letal", "debut_moyen", "fin_moyen", "regle_principale",
                   "agregat_median"],
    "completude": ["id_point", "culture", "horizon", "modele", "stade", "regle", "taux", "statut"],
    "fact_resume_climat": ["id_point", "horizon", "modele", "jours_gel", "jours_chauds", "precip_cumul",
                           "completude"],
}


# =========================================================================== référentiel
def charger_cultures(donnees: Path) -> list[moteur.Culture]:
    """Référentiel candidat : stades de `preparer_referentiel.CULTURES`, règles (seuil_stade, marges) de
    `regles_candidates.csv`, produits par le même passage du générateur que `04_referentiel_candidat.sql`."""
    regles = pd.read_csv(donnees / "reference" / "referentiel" / "candidat" / "regles_candidates.csv", sep=";",
                         keep_default_na=False)
    vide = lambda x: None if x == "" else x          # noqa: E731
    cultures = []
    for code, c in pr.CULTURES.items():
        rs = []
        for _, r in regles[regles["culture"] == code].iterrows():
            marges = (vide(r["m_risque"]), vide(r["m_critique"]), vide(r["m_letal"]))
            rs.append(moteur.Regle(
                code=r["code"], stade=int(r["ordre"]), famille=r["famille"], variable=vide(r["variable"]),
                comparateur=vide(r["comparateur"]), seuil_jour=vide(r["seuil_jour"]), agregat=r["agregat"],
                seuil_stade=float(r["seuil_stade"]), sens=r.get("sens") or "max_tolere",
                eliminatoire=r["eliminatoire"] == "True",
                type_marge=r["type_marge"], marges=marges if r["type_marge"] == "ABSOLUE" else None))
        rs.sort(key=lambda x: x.stade)                # ordre du référentiel conservé à stade égal (tri stable)
        cultures.append(moteur.Culture(
            nom=c["nom"] + " (candidat)", t_base=c["t_base"], t_plafond=c["t_plafond"],
            methode_dj=pr.METHODE_DJ[c["formule"]] if c["t_plafond"] is not None else "SIMPLE",
            stades=[(i, s[0], s[3]) for i, s in enumerate(c["stades"], 1)], regles=rs, saison=c["saison"],
            semis_min=c["semis_min"], semis_max=c["semis_max"],
            kc=pr.EAU.get(code, {}).get("kc", {}), p_eau=pr.EAU.get(code, {}).get("p", 0.5)))
    return cultures


def charger_eau(donnees: Path, source: str) -> dict[str, dict]:
    """Réserve utile (mm) et latitude de chaque point, pour le bilan hydrique. Point sans réserve utile connue
    (mer, frontière) : ru_mm None, la règle d'eau n'y est pas évaluée."""
    f = donnees / "reference" / "sol" / f"reserve_utile_point_{source}.csv"
    if not f.exists():
        log.warning("%s absent : règles d'eau non évaluées", f)
        return {}
    ru = pd.read_csv(f, sep=";")
    return {p: {"ru_mm": None if pd.isna(v) else float(v), "latitude": float(p.split("_")[1])}
            for p, v in zip(ru["id_point"], ru["ru_mm"])}


# =========================================================================== une série
def _jours_semis(c: moteur.Culture, pas: int) -> list[int]:
    if c.semis_max >= c.semis_min:
        return list(range(c.semis_min, c.semis_max + 1, pas))
    return [((d - 1) % 365) + 1 for d in range(c.semis_min, c.semis_max + 366, pas)]


def _date_semis(c: moteur.Culture, campagne: int, jour: int) -> date:
    an = campagne - 1 if c.saison == "HIVER" else campagne
    if c.semis_max < c.semis_min and jour <= c.semis_max:     # fenêtre à cheval sur le 31/12
        an += 1
    return date(an, 1, 1) + timedelta(days=jour - 1)


def _jour_moyen(indices: np.ndarray, serie: moteur.Serie, campagne: np.ndarray) -> int | None:
    """Jour de l'année moyen (1..365) des dates `indices` : moyenne circulaire, pour qu'une récolte qui tombe
    tantôt fin décembre, tantôt début janvier donne une date d'hiver et non le milieu de l'année."""
    if not len(indices):
        return None
    ref = np.array([(date(int(a), 1, 1) - serie.debut).days for a in campagne])
    angle = 2 * np.pi * ((indices - ref) % 365) / 365
    m = np.arctan2(np.sin(angle).mean(), np.cos(angle).mean()) % (2 * np.pi)
    return int(round(m * 365 / (2 * np.pi))) % 365 + 1


def _mode(valeurs: list):
    return Counter(valeurs).most_common(1)[0] if valeurs else (None, 0)


def calculer_serie(id_point: str, modele: str, df: pd.DataFrame, cultures: list[moteur.Culture],
                   params: dict = PARAMS, eau: dict | None = None) -> dict[str, list[list]]:
    """Toutes les lignes de faits d'une série (un point, un modèle)."""
    serie = moteur.preparer_serie(df["date"], df["t_min"], df["t_max"], df["t_moy"], df["precip"])
    out = {t: [] for t in TABLES}
    temp_ok = serie.present["t_min"] & serie.present["t_max"] & serie.present["t_moy"]
    pas = int(params["pas_semis"])
    for lib, a, b in PERIODES:
        i0, i1 = serie.indice(date(a, 1, 1)), serie.indice(date(b, 12, 31))
        jours = i1 - i0 + 1
        lo, hi = max(i0, 0), min(i1, serie.n - 1)
        presents = int(temp_ok[lo:hi + 1].sum()) if hi >= lo else 0
        completude = round(100 * presents / jours, 1)
        if hi >= lo:
            tmin = serie.valeurs["t_min"][lo:hi + 1]
            gel = int(((tmin < 0) & serie.present["t_min"][lo:hi + 1]).sum())
            chaud = int(((serie.valeurs["t_max"][lo:hi + 1] > 25 * moteur.ECHELLE)
                         & serie.present["t_max"][lo:hi + 1]).sum())
            pluie = float(serie.valeurs["precip"][lo:hi + 1].sum()) / moteur.ECHELLE
            n_an = b - a + 1
            out["fact_resume_climat"].append([id_point, lib, modele, round(gel / n_an, 1), round(chaud / n_an, 1),
                                              round(pluie / n_an, 1), completude])

    for c in cultures:
        jours_semis = _jours_semis(c, pas)
        campagnes = np.arange(min(p[1] for p in PERIODES), max(p[2] for p in PERIODES) + 1)
        grille = [(an, j) for an in campagnes for j in jours_semis]
        idx = np.array([serie.indice(_date_semis(c, an, j)) for an, j in grille])
        dans = (idx >= 0) & (idx < serie.n)
        res = moteur.simuler(serie, c, np.where(dans, idx, 0), params, eau=eau)
        res.issue[~dans] = moteur.I_NON_EVAL
        res.score[~dans] = np.nan
        camp = np.array([g[0] for g in grille])
        jour = np.array([g[1] for g in grille])
        cause_stade, cause_regle = _causes(res, c)
        for lib, a, b in PERIODES:
            _periode(out, id_point, modele, c, lib, a, b, serie, res, camp, jour, jours_semis, cause_stade,
                     cause_regle, params, _completude_periode(serie, temp_ok, a, b, c))
    return out


def _completude_periode(serie, temp_ok, a, b, c) -> float:
    """Complétude de la simulation sur la période (D2) : jours présents sur les jours des campagnes."""
    debut = date(a - 1, 7, 1) if c.saison == "HIVER" else date(a, 1, 1)
    i0, i1 = serie.indice(debut), serie.indice(date(b, 12, 31))
    total = i1 - i0 + 1
    lo, hi = max(i0, 0), min(i1, serie.n - 1)
    return round(100 * (int(temp_ok[lo:hi + 1].sum()) if hi >= lo else 0) / total, 1)


def _causes(res: moteur.Resultats, c: moteur.Culture) -> tuple[np.ndarray, np.ndarray]:
    """Par cycle : stade (ordre) et règle (indice) qui bloquent, -1 si aucun."""
    n = len(res.issue)
    stade = np.full(n, -1)
    regle = np.full(n, -1)
    mort = res.issue == moteur.I_LETAL
    for ir in range(len(c.regles)):                      # règle létale : la première au niveau 3
        m = mort & (regle < 0) & (res.niveau[:, ir] == 3)
        regle[m] = ir
    nb = res.issue == moteur.I_NON_BOUCLE
    stade[mort | nb] = res.stade_bloquant[mort | nb] + 1
    vivant = res.issue <= 2
    if len(c.regles):
        pire = np.where(res.niveau >= 0, res.niveau, 0)
        rmax = pire.max(axis=1)
        premiere = np.argmax(pire == rmax[:, None], axis=1)
        m = vivant & (rmax > 0)
        regle[m] = premiere[m]
        stade[m] = np.array([c.regles[i].stade for i in premiere[m]])
    return stade, regle


def _regle(c, rg) -> tuple:
    """(stade, code) d'une règle : le code seul n'est pas unique dans une culture (GEL sur plusieurs stades)."""
    return (None, None) if rg is None else (c.regles[rg].stade, c.regles[rg].code)


def _periode(out, id_point, modele, c, lib, a, b, serie, res, camp, jour, jours_semis, cause_stade, cause_regle,
             params, completude):
    n_annees = b - a + 1
    sel_p = (camp >= a) & (camp <= b)
    scores, lignes_semis, par_date = [], [], {}
    for j in jours_semis:
        sel = sel_p & (jour == j)
        iss = res.issue[sel]
        evalu = iss != moteur.I_NON_EVAL
        n_eval = int(evalu.sum())
        cpt = [int((iss == k).sum()) for k in range(4)]
        cpt[3] += int((iss == moteur.I_NON_BOUCLE).sum())
        score = round(float(np.nanmean(res.score[sel][evalu])), 1) if n_eval else None
        proba = round(sum(cpt[:3]) / n_eval, 2) if n_eval else None
        st, n_st = _mode([int(x) for x in cause_stade[sel][evalu] if x >= 0])
        rg, _ = _mode([int(x) for x in cause_regle[sel][evalu] if x >= 0])
        vivants = np.flatnonzero(sel)[iss <= 2]
        recolte = _jour_moyen(res.fin_stade[vivants, -1], serie, camp[vivants])
        scores.append((j, score))
        par_date[j] = (sel, n_eval, score, proba, st, n_st, rg, recolte)
        lignes_semis.append([id_point, c.nom, lib, modele, j, score, proba, *cpt, n_annees - n_eval,
                             st, *_regle(c, rg), recolte])

    if all(s is None for _, s in scores):
        out["fact_indicateur"].append([id_point, c.nom, lib, modele, None, None, None, None, None, n_annees, 0,
                                       None, None, None, None, None, "NON_EVALUABLE", completude])
        return
    f = moteur.fenetre_semis(scores, params["tolerance_fenetre"])
    sel, n_eval, score, proba, st, n_st, rg, recolte = par_date[f["date_semis_max"]]
    verdict = moteur.verdict_simulation(score, 100 * n_eval / n_annees, params, completude)
    out["fact_indicateur"].append([
        id_point, c.nom, lib, modele, f["debut"], f["fin"], f["date_semis_max"], score, proba, n_annees, n_eval,
        st, round(n_st / n_eval, 2) if st is not None else None, *_regle(c, rg),
        recolte, verdict, completude])
    out["fact_semis"].extend(lignes_semis)

    # fact_stade : chaque date de semis, chaque stade
    for j in jours_semis:
        sel = par_date[j][0]
        ids = np.flatnonzero(sel)
        for i, (ordre, _, _) in enumerate(c.stades):
            atteint = ids[(res.dernier_stade[ids] >= i) & (res.fin_stade[ids, i] >= 0)]
            ir = [k for k, r in enumerate(c.regles) if r.stade == ordre]
            if ir:
                niv = res.niveau[np.ix_(atteint, ir)]
                evalue = (niv >= 0).all(axis=1)
                pire = np.where(evalue, niv.max(axis=1), -1)
            else:
                pire = np.zeros(len(atteint), dtype=int)
            cpt = [int((pire == k).sum()) for k in range(4)]
            debut = res.semis[atteint] if i == 0 else res.fin_stade[atteint, i - 1]
            principale, med = None, None
            if ir:
                hors_ok = [(int((res.niveau[atteint, k] > 0).sum()), -n, k) for n, k in enumerate(ir)]
                n_hors_ok, _, k = max(hors_ok)
                if n_hors_ok:                    # une règle jamais franchie n'est pas une contrainte
                    principale = c.regles[k].code
                    ag = res.agregat[atteint, k]
                    ag = ag[~np.isnan(ag)]
                    med = round(float(np.median(ag)), 2) if len(ag) else None
            out["fact_stade"].append([
                id_point, c.nom, lib, modele, j, ordre, len(atteint), *cpt,
                _jour_moyen(debut + 1, serie, camp[atteint]), _jour_moyen(res.fin_stade[atteint, i], serie,
                                                                          camp[atteint]),
                principale, med])

    # complétude par règle, à la meilleure date de semis
    ids = np.flatnonzero(par_date[f["date_semis_max"]][0])
    for k, r in enumerate(c.regles):
        t = res.taux[ids, k]
        t = t[~np.isnan(t)]
        if not len(t):
            continue
        taux = round(float(t.mean()), 1)
        statut = ("CALCULABLE" if taux >= float(params["stade_calculable_min"]) else
                  "AVEC_RESERVE" if taux >= float(params["stade_reserve_min"]) else "INSUFFISANT")
        out["completude"].append([id_point, c.nom, lib, modele, r.stade, r.code, taux, statut])


# =========================================================================== parcours
def _tache(args):
    chemin, modele, cultures, eau = args
    try:
        df = pd.read_parquet(chemin)
        return calculer_serie(Path(chemin).stem, modele, df, cultures, eau=eau)
    except Exception as e:                               # une série en erreur ne bloque pas les autres
        log.exception("%s %s : %s", modele, chemin, e)
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--donnees", default=str(DONNEES))
    ap.add_argument("--source", default="OPEN_METEO")
    ap.add_argument("--scenario", default="HIGHRESMIP")
    ap.add_argument("--modeles", nargs="*")
    ap.add_argument("--points", nargs="*")
    ap.add_argument("--sortie")
    ap.add_argument("--processus", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args()
    configurer_logs()
    donnees = Path(args.donnees)
    sortie = Path(args.sortie or donnees / "export" / "precalcul" / args.source / args.scenario)
    cultures = charger_cultures(donnees)
    eau = charger_eau(donnees, args.source)
    base = donnees / "series" / args.source / args.scenario
    modeles = args.modeles or sorted(p.name for p in base.iterdir() if p.is_dir())
    for t in TABLES:
        (sortie / t).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(args.processus) as pool:
        for modele in modeles:
            fichiers = sorted((base / modele).glob("*.parquet"))
            if args.points:
                fichiers = [f for f in fichiers if f.stem in set(args.points)]
            sorties = {t: open(sortie / t / f"{modele}.csv", "w", encoding="utf-8", newline="") for t in TABLES}
            ecrivains = {t: csv.writer(f, delimiter=";") for t, f in sorties.items()}
            for t, w in ecrivains.items():
                w.writerow(TABLES[t])
            erreurs = 0
            for i, r in enumerate(pool.map(_tache, [(str(f), modele, cultures, eau.get(f.stem)) for f in fichiers], chunksize=16), 1):
                if r is None:
                    erreurs += 1
                    continue
                for t, lignes in r.items():
                    ecrivains[t].writerows(lignes)
                if i % 500 == 0:
                    log.info("%s : %d / %d séries", modele, i, len(fichiers))
            for f in sorties.values():
                f.close()
            log.info("%s : %d séries, %d en erreur -> %s", modele, len(fichiers), erreurs, sortie)


if __name__ == "__main__":
    main()
