"""Moteur phénologique FLORA2050 (plan 4, décision C4).

Applique `docs/conception/noteConception.md` §4 à §6 (dépôt application) et les décisions du 04/12/2026
(`points-ouverts.md`, A5 et A7). Le calculateur de référence est `tests/jeu_test_moteur/oracle.py` : sur les séries
du jeu T20, le moteur doit donner exactement les mêmes résultats (`tests/test_moteur.py`).

Principe : au lieu de dérouler chaque cycle jour par jour, on calcule une seule fois, sur toute la série, les
SOMMES CUMULÉES (degrés-jours, jours de gel, jours présents...). La fin d'un stade est alors le premier jour où le
cumul dépasse « cumul au début du stade + dj_passage » : une recherche dichotomique (`np.searchsorted`), faite pour
tous les cycles à la fois. L'agrégat d'une règle sur un stade est une différence de deux cumuls. Tous les cycles
d'une série (dates de semis x campagnes) sont donc traités ensemble, en quelques opérations vectorielles.

Exactitude : températures, pluie et degrés-jours sont convertis en ENTIERS (millièmes) avant les cumuls. Les
comparaisons aux bornes (« exactement +25 % ») se font en arithmétique entière, comme l'oracle le fait avec des
fractions : pas d'erreur d'arrondi aux bornes.

Conventions (identiques à l'oracle) :
- le jour du semis n'accumule rien ; le premier jour compté est le lendemain (A1) ;
- le jour qui atteint `dj_passage` appartient au stade qu'il clôt ; aucun surplus n'est reporté (A2) ;
- t_min > t_max : t_min, t_max et t_moy du jour deviennent manquantes, anomalie comptée (§6, T10) ;
- t_moy absente ou hors [t_min ; t_max] avec t_min et t_max présentes : (t_min + t_max) / 2, anomalie comptée (T07) ;
- un jour sans la température nécessaire n'apporte aucun degré-jour (A11).

Décision A5 du 04/12/2026 : plus de coupure par `duree_max_cycle`. Le cycle continue jusqu'à la maturité ou un
LETAL. Seule limite : `duree_limite_cycle` jours après le semis (365 par défaut) ; au-delà, issue NON_BOUCLE
(« pas assez chaud »), comptée comme un échec (score 0). Un cycle trop long est pénalisé par une règle d'agrégat
`duree_cycle` (famille CYCLE), pas tué.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction

import numpy as np

ECHELLE = 1000                    # valeurs stockées en millièmes (entiers)
VARIABLES = ("t_min", "t_max", "t_moy", "precip")
ORDRE_NIVEAUX = ("OK", "RISQUE", "CRITIQUE", "LETAL")
NIV = {n: i for i, n in enumerate(ORDRE_NIVEAUX)}
# Codes d'issue d'un cycle (tableaux numpy) ; -1 = pas encore décidé
ISSUES = ("OK", "RISQUE", "CRITIQUE", "LETAL", "NON_BOUCLE", "NON_EVALUABLE")
I_LETAL, I_NON_BOUCLE, I_NON_EVAL = 3, 4, 5
DUREE_LIMITE_DEFAUT = 365


# =========================================================================== série
@dataclass
class Serie:
    """Une série journalière COMPLÈTE (un jour par date, trous comblés par des valeurs manquantes), nettoyée selon
    §6. Les valeurs sont des entiers en millièmes ; `present[v]` dit si la valeur existe."""
    debut: date
    valeurs: dict[str, np.ndarray]           # int64, 0 là où la valeur manque
    present: dict[str, np.ndarray]           # bool
    anomalie: np.ndarray                     # bool, jour corrigé (§6)

    @property
    def n(self) -> int:
        return len(self.anomalie)

    def indice(self, d: date) -> int:
        return (d - self.debut).days

    def jour(self, i: int) -> date:
        return self.debut + timedelta(days=int(i))


def _milliemes(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(x, dtype=float)
    ok = ~np.isnan(x)
    out = np.zeros(len(x), dtype=np.int64)
    out[ok] = np.rint(x[ok] * ECHELLE).astype(np.int64)
    return out, ok


def preparer_serie(dates, t_min, t_max, t_moy, precip) -> Serie:
    """Construit une Serie à partir de colonnes (dates croissantes, éventuellement avec des jours absents)."""
    jours = np.asarray(pd_dates(dates), dtype="datetime64[D]")
    debut = jours[0].astype(date)
    pos = (jours - jours[0]).astype(np.int64)
    n = int(pos[-1]) + 1
    if n == len(pos) and (np.diff(pos) == 1).all():
        return serie_contigue(debut, t_min, t_max, t_moy, precip)
    brut = []
    for col in (t_min, t_max, t_moy, precip):
        plein = np.full(n, np.nan)
        plein[pos] = np.asarray(col, dtype=float)
        brut.append(plein)
    return serie_contigue(debut, *brut)


def pd_dates(dates):
    """Dates (date, datetime, Timestamp ou texte ISO) en datetime64[D]."""
    try:
        return np.asarray(dates, dtype="datetime64[D]")
    except (TypeError, ValueError):
        return np.array([np.datetime64(str(d)[:10], "D") for d in dates])


def serie_contigue(debut: date, t_min, t_max, t_moy, precip) -> Serie:
    """Série déjà journalière et sans trou de dates (valeurs NaN permises), à partir du jour `debut`."""
    brut = {nom: np.asarray(col, dtype=float) for nom, col in zip(VARIABLES, (t_min, t_max, t_moy, precip))}
    n = len(brut["t_min"])
    val, pres = {}, {}
    for v in VARIABLES:
        val[v], pres[v] = _milliemes(brut[v])
    anomalie = np.zeros(n, dtype=bool)
    # §6 : t_min > t_max -> les trois températures du jour sont manquantes
    inverse = pres["t_min"] & pres["t_max"] & (val["t_min"] > val["t_max"])
    for v in ("t_min", "t_max", "t_moy"):
        pres[v] &= ~inverse
        val[v][inverse] = 0
    anomalie |= inverse
    # A7 (décision du 04/12/2026, contrat §8) : un jour sans t_min ou sans t_max est manquant pour toutes les
    # variables ; t_moy n'est jamais utilisée seule (Open-Meteo : 0 cas sur 6,1 millions de jours tirés au sort)
    sans_bornes = ~(pres["t_min"] & pres["t_max"]) & ~inverse
    for v in VARIABLES:
        pres[v] &= ~sans_bornes
        val[v][sans_bornes] = 0
    # §6 : t_moy absente ou hors bornes -> (t_min + t_max) / 2 (calculée en flottant puis arrondie, comme l'oracle)
    deux = pres["t_min"] & pres["t_max"]
    hors = deux & (~pres["t_moy"] | (val["t_moy"] < val["t_min"]) | (val["t_moy"] > val["t_max"]))
    if hors.any():
        milieu = (brut["t_min"][hors] + brut["t_max"][hors]) / 2
        val["t_moy"][hors] = np.rint(milieu * ECHELLE).astype(np.int64)
        pres["t_moy"][hors] = True
        anomalie |= hors
    return Serie(debut, val, pres, anomalie)


def serie_depuis_dict(serie: dict) -> Serie:
    """Adaptateur pour le format de l'oracle : {date: {"t_min": ..., ...}} (None = absent)."""
    dates = sorted(serie)
    col = {v: [np.nan if serie[d][v] is None else serie[d][v] for d in dates] for v in VARIABLES}
    return preparer_serie(dates, col["t_min"], col["t_max"], col["t_moy"], col["precip"])


# =========================================================================== culture
@dataclass
class Regle:
    code: str
    stade: int                     # ordre du stade (1..n)
    famille: str
    variable: str | None           # None pour l'agrégat duree_cycle
    comparateur: str | None
    seuil_jour: float | None
    agregat: str                   # nb_jours, max_consecutifs, cumul, duree_cycle, satisfaction_eau
    seuil_stade: float
    sens: str                      # max_tolere, min_requis
    eliminatoire: bool
    type_marge: str = "RELATIVE"
    marges: tuple | None = None    # (m_risque, m_critique, m_letal) si ABSOLUE
    seuil_jour_2: float | None = None
    id_regle: int | None = None


@dataclass
class Culture:
    nom: str
    t_base: float
    t_plafond: float | None
    methode_dj: str
    stades: list[tuple[int, str, float]]          # (ordre, nom, dj_passage), triés
    regles: list[Regle]
    saison: str = "PRINTEMPS"
    semis_min: int | None = None
    semis_max: int | None = None
    id_culture: int | None = None
    ids_stades: dict[int, int] = field(default_factory=dict)   # ordre -> id_stade
    kc: dict[int, float] = field(default_factory=dict)          # ordre -> coefficient cultural (FAO-56), eau
    p_eau: float = 0.5                                          # fraction facilement utilisable (FAO-56 tab. 22)


def culture_depuis_json(c: dict) -> Culture:
    """Format des fichiers du jeu T20 (`culture_test.json`)."""
    regles = [Regle(code=r["code"], stade=r["stade"], famille=r["famille"], variable=r.get("variable"),
                    comparateur=r.get("comparateur"), seuil_jour=r.get("seuil_jour"), agregat=r["agregat"],
                    seuil_stade=r["seuil_stade"], sens=r["sens"], eliminatoire=r["eliminatoire"],
                    type_marge=r.get("type_marge", "RELATIVE"),
                    marges=(r.get("m_risque"), r.get("m_critique"), r.get("m_letal")),
                    seuil_jour_2=r.get("seuil_jour_2"))
              for r in c["regles"]]
    stades = sorted((s["ordre"], s["nom"], s["dj_passage"]) for s in c["stades"])
    return Culture(nom=c["nom"], t_base=c["t_base"], t_plafond=c["t_plafond"], methode_dj=c["methode_dj"],
                   stades=stades, regles=regles, saison=c.get("saison", "PRINTEMPS"))


# =========================================================================== cumuls
def degres_jours(serie: Serie, culture: Culture) -> tuple[np.ndarray, np.ndarray]:
    """Degrés-jours de chaque jour, en millièmes (entiers), et masque « jour utilisable » (A11)."""
    base = int(round(culture.t_base * ECHELLE))
    plaf = None if culture.t_plafond is None else int(round(culture.t_plafond * ECHELLE))
    v, p = serie.valeurs, serie.present
    if culture.methode_dj == "MIN_MAX":
        haut = v["t_max"] if plaf is None else np.minimum(v["t_max"], plaf)
        # (t_min + haut) / 2 : la division par 2 peut donner un demi-millième ; on travaille en demi-millièmes
        dj2 = np.maximum(0, v["t_min"] + haut - 2 * base)
        ok = p["t_min"] & p["t_max"]
        return np.where(ok, dj2, 0), ok        # en DEMI-millièmes : voir `_echelle_dj`
    moy = v["t_moy"] if (culture.methode_dj == "SIMPLE" or plaf is None) else np.minimum(v["t_moy"], plaf)
    dj = np.maximum(0, moy - base)
    ok = p["t_moy"]
    return np.where(ok, 2 * dj, 0), ok         # même échelle (demi-millièmes) pour toutes les méthodes


def _echelle_dj(x: float) -> int:
    """dj_passage en demi-millièmes (échelle de `degres_jours`)."""
    return int(round(Fraction(str(x)) * 2 * ECHELLE))


def _cumul(x: np.ndarray) -> np.ndarray:
    """C[i] = somme de x[0..i-1] ; C[0] = 0. La somme sur les jours a+1..b vaut C[b+1] - C[a+1]."""
    c = np.zeros(len(x) + 1, dtype=np.int64)
    np.cumsum(x, out=c[1:])
    return c


def _test_jour(serie: Serie, r: Regle) -> np.ndarray:
    v, p = serie.valeurs[r.variable], serie.present[r.variable]
    s = int(round(Fraction(str(r.seuil_jour)) * ECHELLE))
    if r.comparateur == "ENTRE":
        s2 = int(round(Fraction(str(r.seuil_jour_2)) * ECHELLE))
        t = (v >= s) & (v <= s2)
    else:
        t = {"<": v < s, "<=": v <= s, ">": v > s, ">=": v >= s}[r.comparateur]
    return t & p


# =========================================================================== niveaux
def _fraction(x) -> Fraction:
    return Fraction(str(x))


def niveaux(a_num: np.ndarray, a_den: int, r: Regle, params: dict) -> np.ndarray:
    """Niveau (0 OK .. 3 LETAL) de l'agrégat A = a_num / a_den comparé à S (note §5.1), en arithmétique entière.
    Bornes : RISQUE inclut -m_risque et +m_critique, CRITIQUE inclut +m_letal ; LETAL au-delà, éliminatoire seule."""
    S = _fraction(r.seuil_stade)
    if r.type_marge == "ABSOLUE":
        m_r, m_c, m_l = (_fraction(m) for m in r.marges)
        # e = A - S (max_tolere) ou S - A (min_requis)
        bornes = (S - m_r, S + m_c, S + m_l) if r.sens == "max_tolere" else (S + m_r, S - m_c, S - m_l)
    else:
        m_r, m_c, m_l = (_fraction(params[k]) for k in ("marge_rel_risque", "marge_rel_critique", "marge_rel_letal"))
        bornes = ((S * (1 - m_r), S * (1 + m_c), S * (1 + m_l)) if r.sens == "max_tolere"
                  else (S * (1 + m_r), S * (1 - m_c), S * (1 - m_l)))

    def cmp(borne: Fraction):
        # renvoie (A < borne, A <= borne) en entiers : A * borne.den vs borne.num * a_den
        gauche = a_num.astype(object) * borne.denominator if abs(borne.denominator) > 10**6 else \
            a_num * borne.denominator
        droite = borne.numerator * a_den
        return gauche < droite, gauche <= droite, gauche > droite, gauche >= droite

    b_r, b_c, b_l = bornes
    if r.sens == "max_tolere":
        ok = cmp(b_r)[0]                 # e < -m_r  <=>  A < S(1 - m_r)
        risque = cmp(b_c)[1]             # e <= m_c  <=>  A <= S(1 + m_c)
        critique = cmp(b_l)[1]
    else:
        ok = cmp(b_r)[2]                 # e < -m_r  <=>  A > S(1 + m_r)
        risque = cmp(b_c)[3]             # e <= m_c  <=>  A >= S(1 - m_c)
        critique = cmp(b_l)[3]
    out = np.full(a_num.shape, 3, dtype=np.int8)
    if not r.eliminatoire:
        critique = np.ones_like(ok, dtype=bool)
    out[np.asarray(critique, dtype=bool)] = 2
    out[np.asarray(risque, dtype=bool)] = 1
    out[np.asarray(ok, dtype=bool)] = 0
    return out


def _statut_completude(present: np.ndarray, total: np.ndarray, params: dict) -> np.ndarray:
    """0 CALCULABLE, 1 AVEC_RESERVE, 2 INSUFFISANT ; comparaison exacte 100 x présents >= seuil x total."""
    cal, res = _fraction(params["stade_calculable_min"]), _fraction(params["stade_reserve_min"])
    p100 = 100 * present
    out = np.full(present.shape, 2, dtype=np.int8)
    out[p100 * res.denominator >= res.numerator * total] = 1
    out[p100 * cal.denominator >= cal.numerator * total] = 0
    return out


STATUTS_COMPLETUDE = ("CALCULABLE", "AVEC_RESERVE", "INSUFFISANT")


# =========================================================================== simulation
@dataclass
class Resultats:
    """Résultats de n cycles (un par date de semis donnée), en tableaux."""
    semis: np.ndarray                    # indice du jour de semis dans la série
    issue: np.ndarray                    # code dans ISSUES
    score: np.ndarray                    # float, NaN si non évaluable
    stade_bloquant: np.ndarray           # indice de stade (0..k-1), -1 sinon
    fin_stade: np.ndarray                # (n, k) indice du dernier jour de chaque stade, -1 si non atteint
    dernier_stade: np.ndarray            # dernier stade clos (-1 aucun) : la simulation s'arrête après lui
    niveau: np.ndarray                   # (n, r) 0..3, -1 si non évalué
    agregat: np.ndarray                  # (n, r) float, NaN si non évalué
    taux: np.ndarray                     # (n, r) complétude en %, NaN si non évaluée
    statut: np.ndarray                   # (n, r) 0..2, -1 si non évaluée
    n_anomalies: np.ndarray              # anomalies (§6) sur les jours parcourus

    @property
    def recolte(self) -> np.ndarray:
        """Indice du jour de récolte (fin du dernier stade) pour les cycles bouclés et vivants, -1 sinon."""
        fin = self.fin_stade[:, -1].copy()
        fin[self.issue >= I_LETAL] = -1
        return fin


def simuler(serie: Serie, culture: Culture, semis: np.ndarray, params: dict,
            poids: dict | None = None, eau: dict | None = None) -> Resultats:
    """Simule un cycle par indice de semis. `params` : clés de `param_calcul` (chaînes ou nombres).
    `eau` : {"ru_mm", "latitude"} du point, pour les règles `satisfaction_eau` ; sans elle (ou sans réserve utile
    connue), ces règles ne sont pas évaluées (niveau -1) et le cycle reste évaluable sur les autres."""
    poids = poids or {}
    semis = np.asarray(semis, dtype=np.int64)
    n, N = len(semis), serie.n
    limite = int(params.get("duree_limite_cycle", DUREE_LIMITE_DEFAUT))
    dj, _ = degres_jours(serie, culture)
    C = _cumul(dj)                                   # C[i+1] = cumul jusqu'au jour i inclus
    k = len(culture.stades)
    regles = culture.regles
    nr = len(regles)

    # --- fins de stade : premier jour j > début tel que C[j+1] - C[début+1] >= dj_passage
    fin = np.full((n, k), -1, dtype=np.int64)
    debut = semis.copy()                              # le stade 1 commence le lendemain du semis
    atteint = np.ones(n, dtype=bool)
    for i, (_, _, djp) in enumerate(culture.stades):
        cible = C[np.clip(debut + 1, 0, N)] + _echelle_dj(djp)
        j = np.searchsorted(C, cible, side="left") - 1  # C[j+1] >= cible
        ok = atteint & (j < N) & (j - semis <= limite)
        fin[ok, i] = j[ok]
        atteint = ok
        debut = np.where(ok, j, debut)

    # --- cumuls par règle
    pres_cum = {v: _cumul(serie.present[v].astype(np.int64)) for v in VARIABLES}
    cumuls = []
    for r in regles:
        if r.agregat == "nb_jours":
            cumuls.append(_cumul(_test_jour(serie, r).astype(np.int64)))
        elif r.agregat == "cumul":
            cumuls.append(_cumul(serie.valeurs[r.variable]))
        else:
            cumuls.append(None)
    anom_cum = _cumul(serie.anomalie.astype(np.int64))
    eau_ok = eau is not None and eau.get("ru_mm") is not None and eau["ru_mm"] == eau["ru_mm"] and eau["ru_mm"] > 0
    satisf = _satisfaction_eau(serie, culture, semis, fin, eau) if eau_ok and any(
        r.agregat == "satisfaction_eau" for r in regles) else None

    issue = np.full(n, -1, dtype=np.int8)
    stade_bloq = np.full(n, -1, dtype=np.int8)
    niveau = np.full((n, nr), -1, dtype=np.int8)
    agregat = np.full((n, nr), np.nan)
    taux = np.full((n, nr), np.nan)
    statut = np.full((n, nr), -1, dtype=np.int8)
    pen = {0: Fraction(0), 1: _fraction(params["penalite_risque"]), 2: _fraction(params["penalite_critique"])}
    facteur = np.ones(n)
    dernier_jour = semis.copy()                       # pour compter les anomalies sur les jours parcourus
    atteint_dernier = np.full(n, k - 1, dtype=np.int8)  # dernier stade clos et enregistré

    for i, (ordre, _, _) in enumerate(culture.stades):
        en_cours = issue < 0
        # stade non atteint : au-delà de la limite -> NON_BOUCLE ; au-delà des données -> NON_EVALUABLE
        manque = en_cours & (fin[:, i] < 0)
        if manque.any():
            # la limite tombe-t-elle dans les données ? oui : NON_BOUCLE ; non : on ne sait pas, NON_EVALUABLE
            limite_dans_donnees = semis + limite < N
            nb = manque & limite_dans_donnees
            issue[nb] = I_NON_BOUCLE
            dernier_jour[nb] = (semis + limite)[nb]
            ne = manque & ~limite_dans_donnees
            issue[ne] = I_NON_EVAL
            dernier_jour[ne] = N - 1
            stade_bloq[manque] = i
            atteint_dernier[manque] = i - 1
        en_cours = issue < 0
        a = (semis if i == 0 else fin[:, i - 1])       # jours a+1 .. b
        b = fin[:, i]
        a_, b_ = np.where(en_cours, a, 0), np.where(en_cours, b, 0)
        longueur = b_ - a_
        for ir, r in enumerate(regles):
            if r.stade != ordre:
                continue
            en_cours = issue < 0
            if r.agregat == "satisfaction_eau" and satisf is None:
                continue                                   # réserve utile inconnue : règle non évaluée
            if r.agregat == "duree_cycle":
                pres = longueur
            elif r.agregat == "satisfaction_eau":
                pres = satisf[1][:, i]
            else:
                pres = pres_cum[r.variable][b_ + 1] - pres_cum[r.variable][a_ + 1]
            st = _statut_completude(pres, np.maximum(longueur, 1), params)
            statut[en_cours, ir] = st[en_cours]
            taux[en_cours, ir] = (100 * pres / np.maximum(longueur, 1))[en_cours]
            insuff = en_cours & (st == 2)
            issue[insuff] = I_NON_EVAL
            dernier_jour[insuff] = b_[insuff]
            stade_bloq[insuff] = i
            atteint_dernier[insuff] = i
            en_cours = issue < 0
            # agrégat (numérateur entier et dénominateur)
            if r.agregat == "nb_jours":
                a_num, a_den = cumuls[ir][b_ + 1] - cumuls[ir][a_ + 1], 1
            elif r.agregat == "cumul":
                a_num, a_den = cumuls[ir][b_ + 1] - cumuls[ir][a_ + 1], ECHELLE
            elif r.agregat == "duree_cycle":
                a_num, a_den = b_ - semis, 1               # jours du semis à la fin de ce stade
            elif r.agregat == "satisfaction_eau":          # ΣETR / ΣETM, en millièmes
                a_num, a_den = satisf[0][:, i], ECHELLE
            else:                                          # max_consecutifs
                t = _test_jour(serie, r)
                a_num = np.zeros(n, dtype=np.int64)
                for c in np.flatnonzero(en_cours):
                    a_num[c] = _plus_longue_suite(t[a_[c] + 1:b_[c] + 1])
                a_den = 1
            niv = niveaux(np.asarray(a_num, dtype=np.int64), a_den, r, params)
            niveau[en_cours, ir] = niv[en_cours]
            agregat[en_cours, ir] = (np.asarray(a_num) / a_den)[en_cours]
            letal = en_cours & (niv == 3)
            issue[letal] = I_LETAL
            stade_bloq[letal] = i
            dernier_jour[letal] = b_[letal]
            atteint_dernier[letal] = i
            # facteur de score (cycles toujours en cours)
            w = _fraction(poids.get(r.famille, 1))
            for code_niv in (1, 2):
                f = float(1 - min(Fraction(1), w * pen[code_niv]))
                m = (issue < 0) & (niv == code_niv)
                facteur[m] *= f
        dernier_jour = np.where(issue < 0, fin[:, i], dernier_jour)

    vivant = issue < 0
    # issue d'un cycle bouclé : son pire niveau (OK, RISQUE ou CRITIQUE)
    pire = np.where(niveau >= 0, niveau, 0).max(axis=1) if nr else np.zeros(n, dtype=np.int8)
    issue[vivant] = pire[vivant]
    score = np.where(vivant, np.round(100 * facteur, 1), np.nan)
    score[(issue == I_LETAL) | (issue == I_NON_BOUCLE)] = 0.0
    n_anom = anom_cum[np.clip(dernier_jour + 1, 0, N)] - anom_cum[np.clip(semis + 1, 0, N)]
    return Resultats(semis=semis, issue=issue, score=score, stade_bloquant=stade_bloq, fin_stade=fin, dernier_stade=atteint_dernier,
                     niveau=niveau, agregat=agregat, taux=taux, statut=statut, n_anomalies=n_anom)


def _satisfaction_eau(serie: Serie, culture: Culture, semis: np.ndarray, fin: np.ndarray, eau: dict):
    """Bilan hydrique FAO-56 de chaque cycle (`jimmy_data.bilan_hydrique`), tous les cycles à la fois.

    Réservoir plein au semis ; Kc constant par stade (`culture.kc`) ; ETo de Hargreaves. Renvoie, par cycle et par
    stade, ΣETR / ΣETM en millièmes (entiers ; 1000 si ETM nulle) et le nombre de jours où le bilan est calculé
    (jours présents), pour la complétude."""
    from jimmy_data import bilan_hydrique as bh
    n, k = fin.shape
    N = serie.n
    jours = np.datetime64(serie.debut, "D") + np.arange(N)
    jours_an = (jours - jours.astype("datetime64[Y]")).astype(np.int64) + 1
    v = {x: serie.valeurs[x] / ECHELLE for x in ("t_min", "t_max", "t_moy", "precip")}
    present = serie.present["t_min"] & serie.present["t_max"] & serie.present["t_moy"] & serie.present["precip"]
    eto = bh.eto_hargreaves(v["t_min"], v["t_max"], v["t_moy"], bh.rayonnement_extraterrestre(eau["latitude"],
                                                                                              jours_an))
    ru, raw = float(eau["ru_mm"]), culture.p_eau * float(eau["ru_mm"])
    fin_max = np.where(fin >= 0, fin, semis[:, None]).max(axis=1)
    L = int((fin_max - semis).max()) if n else 0
    kc_stade = np.array([culture.kc.get(o, 0.0) for o, _, _ in culture.stades])
    dep = np.zeros(n)
    etr_c = np.zeros((n, L + 1))
    etm_c = np.zeros((n, L + 1))
    pres_c = np.zeros((n, L + 1), dtype=np.int64)
    for d in range(1, L + 1):
        j = np.minimum(semis + d, N - 1)
        actif = semis + d <= fin_max
        stade = (fin < (semis + d)[:, None]).sum(axis=1)          # stades déjà clos = indice du stade en cours
        kc = kc_stade[np.minimum(stade, k - 1)]
        ok = actif & present[j]
        m = kc * eto[j]
        ks = np.where(dep <= raw, 1.0, np.clip((ru - dep) / max(ru - raw, 1e-9), 0, 1))
        etr = np.where(ok, ks * m, 0.0)
        dep = np.where(ok, np.clip(dep - v["precip"][j] + etr, 0, ru), dep)
        etr_c[:, d] = etr_c[:, d - 1] + etr
        etm_c[:, d] = etm_c[:, d - 1] + np.where(ok, m, 0.0)
        pres_c[:, d] = pres_c[:, d - 1] + ok
    ratio = np.zeros((n, k), dtype=np.int64)
    pres = np.zeros((n, k), dtype=np.int64)
    rows = np.arange(n)
    for i in range(k):
        a = (np.zeros(n, dtype=np.int64) if i == 0 else np.clip(fin[:, i - 1] - semis, 0, L))
        b = np.clip(np.where(fin[:, i] >= 0, fin[:, i] - semis, a), 0, L)
        etm = etm_c[rows, b] - etm_c[rows, a]
        etr = etr_c[rows, b] - etr_c[rows, a]
        ratio[:, i] = np.where(etm > 0, np.round(ECHELLE * etr / np.where(etm > 0, etm, 1)), ECHELLE)
        pres[:, i] = pres_c[rows, b] - pres_c[rows, a]
    return ratio, pres


def _plus_longue_suite(t: np.ndarray) -> int:
    if not t.any():
        return 0
    x = np.concatenate(([0], t.astype(np.int8), [0]))
    d = np.diff(x)
    return int((np.flatnonzero(d == -1) - np.flatnonzero(d == 1)).max())


# =========================================================================== adaptateur T20
def simuler_cycle(serie: dict, culture: dict, date_semis: date, params: dict | None = None,
                  poids: dict | None = None) -> dict:
    """Même signature et même sortie que `oracle.simuler_cycle` (jeu T20)."""
    params = dict(params or culture["params"])
    s = serie_depuis_dict(serie)
    c = culture_depuis_json(culture)
    i0 = s.indice(date_semis)
    r = simuler(s, c, np.array([i0]), params, poids)
    code = ISSUES[r.issue[0]]
    out = {"issue": code, "score": None if np.isnan(r.score[0]) else float(r.score[0]), "stade_bloquant": None,
           "recolte": None, "niveaux": {}, "agregats": {}, "completude": {}, "n_anomalies": int(r.n_anomalies[0]),
           "stades": {}}
    if r.stade_bloquant[0] >= 0 and code in ("LETAL", "NON_BOUCLE"):
        out["stade_bloquant"] = c.stades[r.stade_bloquant[0]][1]
    if r.recolte[0] >= 0:
        out["recolte"] = s.jour(r.recolte[0]).isoformat()
    for i, (_, nom, _) in enumerate(c.stades):
        if i <= r.dernier_stade[0]:
            a = i0 if i == 0 else r.fin_stade[0, i - 1]
            out["stades"][nom] = (s.jour(a + 1).isoformat(), s.jour(r.fin_stade[0, i]).isoformat())
    for j, rg in enumerate(c.regles):
        if r.statut[0, j] >= 0:
            out["completude"][rg.code] = (float(r.taux[0, j]), STATUTS_COMPLETUDE[r.statut[0, j]])
        if r.niveau[0, j] >= 0:
            out["niveaux"][rg.code] = ORDRE_NIVEAUX[r.niveau[0, j]]
            a = r.agregat[0, j]
            out["agregats"][rg.code] = int(a) if rg.agregat != "cumul" else float(a)
    return out


# =========================================================================== période : fenêtre et verdict
def fenetre_semis(scores: list[tuple[int, float | None]], tolerance) -> dict:
    """Note §5.3 et A8 : plus grand bloc de dates contiguës dont le score est >= meilleur - tolérance. À longueur
    égale : le bloc du meilleur score, puis le plus précoce."""
    valides = [s for _, s in scores if s is not None]
    meilleur = max(valides)
    seuil = _fraction(meilleur) - _fraction(tolerance)
    blocs, courant = [], []
    for d, s in scores:
        if s is not None and _fraction(s) >= seuil:
            courant.append((d, s))
        else:
            if courant:
                blocs.append(courant)
            courant = []
    if courant:
        blocs.append(courant)
    blocs.sort(key=lambda b: (-len(b), -max(s for _, s in b)))   # sort stable : le plus précoce à égalité
    b = blocs[0]
    m = max(s for _, s in b)
    return {"debut": b[0][0], "fin": b[-1][0], "date_semis_max": next(d for d, s in b if s == m),
            "meilleur_score": meilleur}


def verdict_simulation(meilleur_score, part_evaluable, params, completude_horizon=100) -> str:
    if _fraction(completude_horizon) < _fraction(params["horizon_vote_min"]):
        return "NON_EVALUABLE"
    if _fraction(part_evaluable) < _fraction(params["evaluable_min_pct"]):
        return "NON_EVALUABLE"
    s = _fraction(meilleur_score)
    if s >= _fraction(params["verdict_viable_min"]):
        return "VIABLE"
    if s >= _fraction(params["verdict_risque_min"]):
        return "A_RISQUE"
    return "NON_VIABLE"
