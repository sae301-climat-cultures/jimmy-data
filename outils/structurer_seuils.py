"""Structure l'agrégat de recherche des seuils (seuils_toutes_cultures.csv) en un référentiel utilisable.

    python outils/structurer_seuils.py docs/seuils-toutes-cultures/seuils_toutes_cultures.csv docs/seuils-toutes-cultures

L'agrégat de recherche est le fichier qu'on complète (une ligne par valeur trouvée, avec sa source) : c'est le
document du rendu. Le référentiel structuré en est tiré ; on ne le modifie jamais à la main.

Sorties (séparateur ;, UTF-8 avec BOM pour Excel) :
  seuils_toutes_cultures.csv      le tableau de recherche (v2), verifie_par complété (Lord, 11/12/2026)
  referentiel/sources.csv         une ligne par document
  referentiel/seuils.csv          une ligne par valeur chiffrée, vocabulaire fermé
  referentiel/notes.csv           le qualitatif, le non sourcé, le non trouvé
  referentiel/seuils_retenus.csv  une ligne par seuil, la valeur retenue : le fichier d'import dans la base
                                  (choix lus dans referentiel/choix_seuils.csv, écrit à la main)
  referentiel/referentiel_seuils.xlsx   les trois tableaux + les listes de valeurs permises
Les règles de classement sont ci-dessous : les relire avant de changer un libellé.
"""
import csv
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

VERIFIE_PAR, DATE_VERIF = "Lord", "2026-12-11"

CULTURES = {"Blé tendre d'hiver": "BLE", "Orge d'hiver": "ORGE", "Maïs grain": "MAIS", "Colza d'hiver": "COLZA",
            "Tournesol": "TOURNESOL", "Soja": "SOJA", "Betterave sucrière": "BETTERAVE",
            "Pomme de terre": "POMME_DE_TERRE", "Vigne (raisin de cuve)": "VIGNE", "Olivier": "OLIVIER"}

# --- Indicateurs : (motif sur le paramètre d'origine, code, variable météo par défaut, description) -----------------
INDICATEURS = [
    (r"^kc_(ini|mid|end)$", "COEF_CULTURAL_KC", "", "Coefficient cultural FAO (ETc = Kc × ET0), par phase"),
    (r"huglin|winkler|^gsr_|^gst$|indice_bioclim|indice_fraicheur|indice_secheresse", "INDICE_VITICOLE", "",
     "Indice bioclimatique de la vigne (Huglin, Winkler, GST, fraîcheur des nuits, sécheresse de Riou)"),
    (r"mildiou", "RISQUE_MALADIE", "t_moy", "Température favorable à une maladie"),
    (r"periode_semis|^semis_m(in|ax)$", "DATE_SEMIS", "", "Période ou bornes de semis"),
    (r"periode_recolte", "DATE_RECOLTE", "", "Période de récolte"),
    (r"t_semis_sol|t_sol_semis", "T_SOL_SEMIS", "t_sol", "Température du sol minimale pour semer"),
    (r"besoin_froid|froid_dma|froid_optimum|froid_plage|induction_jour", "BESOIN_FROID", "",
     "Besoin en froid hivernal (unités de froid, températures efficaces)"),
    (r"vernalisation_plage|vernalisation_inefficace", "T_VERNALISATION", "t_moy",
     "Températures efficaces pour la vernalisation"),
    (r"vernalisation", "JOURS_VERNALISATION", "", "Nombre de jours vernalisants nécessaires"),
    (r"cycle_long|duree_max_cycle", "DUREE_MAX_CYCLE", "", "Durée maximale du cycle avant échec"),
    (r"^duree_cycle", "DUREE_CYCLE", "", "Durée publiée ou observée du cycle (ce n'est pas un maximum)"),
    (r"froid_meiose", "FROID", "t_min",
     "Froid non gélif (au-dessus de 0 °C) qui perturbe un stade sensible, ex. la méiose des céréales"),
    (r"gel_sensibilite", "GEL", "t_min", "Température minimale qui cause des dégâts de gel"),
    (r"^gel", "GEL", "t_min", "Température minimale qui cause des dégâts de gel"),
    (r"^t_base|croissance_t_min", "T_BASE", "t_moy", "Zéro de végétation : base du calcul des degrés-jours"),
    (r"plafond", "T_PLAFOND", "t_moy", "Température au-delà de laquelle les degrés-jours n'augmentent plus"),
    (r"t_opt(imale)?_min", "T_OPTIMALE_MIN", "t_moy", "Bas de la plage de température optimale"),
    (r"t_opt(imale)?_max", "T_OPTIMALE_MAX", "t_moy", "Haut de la plage de température optimale"),
    (r"^t_opt", "T_OPTIMALE", "t_moy", "Température optimale (valeur ou plage)"),
    (r"stress|chaleur|echaudage|arret_remplissage|seuil_letal_baie", "CHALEUR", "t_max",
     "Température maximale qui cause un stress ou des dégâts de chaleur"),
    (r"degres_jours|^gdd", "DEGRES_JOURS", "", "Cumul de degrés-jours pour passer d'une phase à une autre"),
    (r"besoin_eau|eau_besoin|pluviometrie|eau_consommation", "BESOIN_EAU", "", "Besoin ou consommation en eau"),
    (r"deficit|satisfaction_eau|eau_vegetative|eau_sensibilite|eau_stade", "DEFICIT_EAU", "",
     "Déficit ou satisfaction des besoins en eau, et stades sensibles"),
]

# --- Phases (ordre du cycle) et mots qui les reconnaissent, du plus précis au plus général ------------------------------
PHASES = ["SEMIS", "LEVEE", "VEGETATIF", "HIVER", "DEBOURREMENT", "MONTAISON", "MEIOSE", "EPIAISON", "FLORAISON",
          "REMPLISSAGE", "MATURITE", "CYCLE"]
DESCRIPTION_PHASES = {
    "SEMIS": "Semis, germination", "LEVEE": "Levée",
    "VEGETATIF": "Croissance végétative : feuilles, rosette, tallage, jeunes plantes",
    "HIVER": "Automne-hiver : repos, dormance, endurcissement, vernalisation, besoin en froid",
    "DEBOURREMENT": "Reprise des pérennes : pointe verte, débourrement, jeunes pousses",
    "MONTAISON": "Montaison : épi 1 cm, 2 nœuds, dernière feuille (céréales), C2-D2 (colza)",
    "MEIOSE": "Méiose pollinique (céréales), autour de la fin de montaison",
    "EPIAISON": "Épiaison (céréales)", "FLORAISON": "Boutons, floraison, pollinisation, fécondation",
    "REMPLISSAGE": "Après floraison : remplissage du grain, siliques, maturation des baies",
    "MATURITE": "Maturité, fin de cycle, récolte", "CYCLE": "Tout le cycle, la saison ou l'année",
}
MOTS = [
    ("MEIOSE", r"meiose"),
    ("HIVER", r"induction"),
    ("DEBOURREMENT", r"pointe.?verte|debourrement|jeunes pousses|coton"),
    ("MONTAISON", r"epi.?1.?cm|epi1cm|1.?n(oe|œ)ud|2.?n(oe|œ)uds|2noeuds|montaison|derniere feuille|c2_d2"),
    ("EPIAISON", r"epiaison"),
    ("MATURITE", r"maturite des tubercules"),
    ("REMPLISSAGE", r"tubercule|remplissage|silique|grain pateux|soies|maturation|baie"),
    ("FLORAISON", r"florai|bouton|pollen|pollinisation|fecondation|florale|f1_g1|fleur"),
    ("MATURITE", r"sucres|maturite|recolte|grain (a )?3\d|35 %|% ms|fin de cycle|fin de saison|^fin\b|\bfin \(|_end|ensilage"),
    ("SEMIS", r"semis|germination|plantation"),
    ("LEVEE", r"levee"),
    ("HIVER", r"hiver|automne|repos|rest\b|dormant|dormance|endurci|vernalis|rusticite|froid|induction|types hiver"),
    ("VEGETATIF", r"feuille|plantule|rosette|tallage|croissance|vegetati|jeune|photosynthese|initial|_ini\b|early growth|racines"),
    ("CYCLE", r"."),
]
FAO_KC = {"kc_ini": ("SEMIS", "VEGETATIF"), "kc_mid": ("FLORAISON", ""), "kc_end": ("MATURITE", "")}


def plat(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").replace("’", "'")


def phase_de(t: str) -> str:
    t = plat(t).strip()
    if not t:
        return ""
    for code, motif in MOTS:
        if re.search(motif, t):
            return code
    return ""


def phases(stade: str, parametre: str, indicateur: str) -> tuple[str, str]:
    """(phase, phase_fin) : phase_fin seulement pour un intervalle « de … à … »."""
    if parametre in FAO_KC:
        return FAO_KC[parametre]
    if indicateur == "INDICE_VITICOLE" and phase_de(stade) not in ("MATURITE",):
        return "CYCLE", ""
    if indicateur == "T_BASE" and re.search(r"zero de vegetation|periode vegetative", plat(stade)):
        return "CYCLE", ""
    stade = re.sub(r"\(depuis[^)]*\)", "", stade)   # « (depuis la levée) » dit d'où l'on compte, pas la phase
    s = plat(stade)
    morceaux = None
    if "→" in s:
        morceaux = s.split("→", 1)
    elif re.search(r"\s+a\s+", s):
        morceaux = re.split(r"\s+a\s+", s, maxsplit=1)
    elif re.fullmatch(r"[a-z]+_[a-z]+", s) and all(phase_de(x) not in ("", "CYCLE") for x in s.split("_")):
        morceaux = s.split("_", 1)
    if morceaux:
        d, f = phase_de(morceaux[0]), phase_de(morceaux[1])
        if d not in ("", "CYCLE") and f not in ("", "CYCLE") and d != f:
            return d, f
        if d == f and d not in ("", "CYCLE") and indicateur == "DEGRES_JOURS":
            return d, ""                       # intervalle à l'intérieur d'une même phase
    p = phase_de(stade) if stade.strip() else ""
    if p in ("", "CYCLE"):  # le paramètre donne parfois la phase (gel_floraison, gdd_semis_levee…)
        m = re.match(r"^gdd_([a-z0-9]+)_([a-z0-9]+)", parametre)
        if m and phase_de(m.group(1)) not in ("", "CYCLE") and phase_de(m.group(2)) not in ("", "CYCLE"):
            return phase_de(m.group(1)), phase_de(m.group(2))
        q = phase_de(parametre.replace("_", " "))
        p = q if q not in ("", "CYCLE") else (p or "CYCLE")
    if parametre == "degres_jours_passage" or plat(stade) == "f1_g1":
        return p, ""                           # durée de la phase elle-même, pas un cumul depuis le semis
    if indicateur == "DEGRES_JOURS" and p not in ("CYCLE", "SEMIS"):
        return "SEMIS", p                      # cumul depuis le semis jusqu'à la phase nommée
    if indicateur == "DEGRES_JOURS" and p == "CYCLE":
        return "SEMIS", "MATURITE"
    return p, ""


def indicateur_de(parametre: str):
    p = plat(re.sub(r"\s*\(.*\)", "", parametre))
    for motif, code, var, _ in INDICATEURS:
        if re.search(motif, p):
            return code, var
    return "", ""


# --- Unités ------------------------------------------------------------------------------------------------------
def unite(u: str, indicateur: str, var: str):
    """(unité normalisée, base des degrés-jours, plafond, variable météo, mesure, reste à mettre en conditions)"""
    brut, p = u.strip(), plat(u)
    base = plafond = mesure = ""
    m = re.search(r"base (\d+(?:,\d+)?)(?:-(\d+))?", p)
    if m:
        base, plafond = m.group(1), m.group(2) or ""
    m = re.search(r"ecret\. ?(\d+)", p)
    if m:
        plafond = m.group(1)
    if re.search(r"\(tn|tn sous abri|\btn\)", p):
        var = "t_min"
    elif re.search(r"\(tx|tx\b", p):
        var = "t_max"
    elif "tmoy" in p or "moyenne journaliere" in p or "tmin moy" in p:
        var = "t_moy" if "tmin moy" not in p else "t_min"
    elif "(sol" in p:
        var = "t_sol"
    elif "(baie" in p:
        var = "t_baie"
    elif "horaire" in p:
        var = "t_horaire"
    if "sous abri" in p:
        mesure = "ABRI"
    elif "au champ" in p:
        mesure = "CHAMP"
    if p.startswith("°c·j") or p.startswith("°c.j"):
        norme = "°C·j"
    elif p.startswith("°c"):
        norme = "°C"
    elif p.startswith("mm/jour"):
        norme = "mm/jour"
    elif p.startswith("mm"):
        norme = "mm"
    elif p.startswith("jour de l'annee"):
        norme = "jour de l'année"
    elif p.startswith("jours"):
        norme = "jours"
    elif p.startswith("%"):
        norme = "%"
    elif p.startswith("cu"):
        norme = "unités de froid"
    elif p.startswith("etr/etm"):
        norme = "rapport ETR/ETM"
    elif p in ("—", "", "description"):
        norme = "sans unité" if p != "description" else "texte"
    else:
        norme = brut
    reste = "" if brut in ("°C", "°C·j", "°C.j", "mm", "jours", "—", "", "%", "description") else brut
    return norme, base, plafond, var, mesure, reste


def statut_de(r) -> str:
    s = plat(r["statut"])
    if s.startswith("verifi"):
        return "CONCORDANTE"
    if s.startswith("contradictoire"):
        return "CONTRADICTOIRE"
    if s.startswith("estimation"):
        return "ESTIMATION"
    return "SOURCE_UNIQUE"


def nombre(v: str) -> bool:
    return bool(re.fullmatch(r"\s*-?\d+(?:[.,]\d+)?\s*", v or ""))


def ecrire(chemin: Path, lignes: list[dict], colonnes: list[str]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, colonnes, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def agregat_excel(lignes: list[dict], colonnes: list[str], chemin: Path) -> None:
    """Agrégat de recherche pour le rendu : un onglet À lire, tous les seuils, puis un onglet par culture."""
    import pandas as pd
    df = pd.DataFrame(lignes, columns=colonnes)
    lire = pd.DataFrame({"À lire": [
        "Agrégat de recherche des seuils de cultures, SAÉ 3.01 FLORA2050 (J1 + J2).",
        "Une ligne = une valeur trouvée, avec sa source (organisme, titre, url, citation, date de consultation).",
        "origine : d'où vient la ligne (J1-seuils, J1-fiche-culture, J1-amorcage-non-source, J2-valeurs-sourcees, "
        "J2-retenu-application, J2-recherche-11-12, J2-recherche-14-12).",
        "statut : accord entre sources tel que relevé ; verifie_par : qui a relu (« À RELIRE » = pas encore relu).",
        "Les valeurs « J1-amorcage-non-source » viennent du jeu d'amorçage du prof : non sourcées, jamais utilisées.",
        "Le référentiel utilisé concrètement est tiré de ce tableau : referentiel/referentiel_seuils.xlsx.",
        f"{len(df)} lignes, {df['culture'].nunique()} cultures, {df['url'].replace('', None).nunique()} URL distinctes."]})
    with pd.ExcelWriter(chemin, engine="openpyxl") as x:
        lire.to_excel(x, sheet_name="A lire", index=False)
        x.sheets["A lire"].column_dimensions["A"].width = 120
        onglets = [("Tous les seuils", df)] + [(c[:31], df[df["culture"] == c]) for c in sorted(df["culture"].unique())]
        for nom, d in onglets:
            nom = nom.replace("'", " ").replace("(", "").replace(")", "")[:31]
            d.to_excel(x, sheet_name=nom, index=False)
            f = x.sheets[nom]
            f.freeze_panes = "D2"
            f.auto_filter.ref = f.dimensions
            for col in f.columns:
                f.column_dimensions[col[0].column_letter].width = min(40, max(9, *(len(str(c.value or "")) for c in col[:60])))


# --- Choix d'une valeur par seuil (décidé le 17/12/2026) ---------------------------------------------------------------
# Un seuil = une culture × un indicateur × une phase (× une variante quand les sources parlent de choses différentes :
# blé endurci ou non, dégâts graves, variété…). Quand plusieurs lignes décrivent le même seuil, referentiel/choix_seuils.csv
# dit laquelle est retenue et pourquoi (ordre : valeur de l'application, source primaire française, valeur propre au
# stade, la plus récente). Les autres lignes restent dans seuils.csv, marquées « non ».
PLAGES = {"DATE_SEMIS", "DEGRES_JOURS", "T_VERNALISATION", "T_OPTIMALE", "JOURS_VERNALISATION", "BESOIN_FROID",
          "INDICE_VITICOLE"}   # seuils qui sont par nature une fenêtre : on garde min et max
DEGATS_FROID, DEGATS_CHAUD = {"GEL", "FROID"}, {"CHALEUR"}


def code_seuil(s: dict, variante: str) -> str:
    phase = s["phase"] + (f"-{s['phase_fin']}" if s["phase_fin"] else "")
    return ".".join(x for x in (s["culture_code"], s["indicateur"], phase, s["niveau"], variante) if x)


def valeur_unique(s: dict) -> tuple[str, str]:
    """Une seule valeur pour un seuil qui n'est pas une fenêtre, et comment on l'a obtenue."""
    if nombre(s["valeur"]):
        return s["valeur"], ""
    bornes = [float(v) for v in (s["valeur_min"], s["valeur_max"]) if nombre(v)]
    texte = lambda x: f"{x:g}"
    if len(bornes) == 1:
        return texte(bornes[0]), ""
    if s["indicateur"] in DEGATS_FROID:
        return texte(max(bornes)), f"borne la plus chaude de {texte(min(bornes))} à {texte(max(bornes))} (début des dégâts)"
    if s["indicateur"] in DEGATS_CHAUD:
        return texte(min(bornes)), f"borne la plus basse de {texte(min(bornes))} à {texte(max(bornes))} (début des dégâts)"
    return texte(sum(bornes) / 2), f"milieu de la fourchette {texte(min(bornes))} à {texte(max(bornes))}"


def choisir(seuils: list[dict], chemin_choix: Path) -> list[dict]:
    choix = {}
    if chemin_choix.exists():
        with open(chemin_choix, encoding="utf-8-sig", newline="") as f:
            choix = {r["id_seuil"]: r for r in csv.DictReader(f, delimiter=";")}
    inconnus = set(choix) - {s["id_seuil"] for s in seuils}
    if inconnus:
        sys.exit(f"choix_seuils.csv cite des lignes absentes de seuils.csv : {sorted(inconnus)}")
    groupes: dict[str, list[dict]] = {}
    for s in seuils:
        c = choix.get(s["id_seuil"], {})
        s["seuil"] = code_seuil(s, c.get("variante", ""))
        s["retenu"], s["raison_choix"] = c.get("choix", ""), c.get("raison", "")
        groupes.setdefault(s["seuil"], []).append(s)
    retenus = []
    for code, lignes in groupes.items():
        if len(lignes) == 1 and not lignes[0]["retenu"]:
            lignes[0]["retenu"], lignes[0]["raison_choix"] = "oui", "Seule valeur trouvée"
        oui = [l for l in lignes if l["retenu"] == "oui"]
        bmin = [l for l in lignes if l["retenu"] == "min"]
        bmax = [l for l in lignes if l["retenu"] == "max"]
        if not (len(oui) == 1 and not bmin and not bmax) and not (not oui and len(bmin) == 1 and len(bmax) == 1):
            sys.exit(f"Seuil {code} : il faut une ligne « oui » (ou une « min » et une « max ») dans choix_seuils.csv, "
                     f"lignes {[l['id_seuil'] for l in lignes]}")
        s = oui[0] if oui else bmin[0]
        forme = "PLAGE" if s["indicateur"] in PLAGES else "VALEUR"
        valeur, vmin, vmax, calcul = s["valeur"], s["valeur_min"], s["valeur_max"], ""
        if not oui:   # fenêtre faite de deux lignes : début et fin
            valeur, vmin, vmax = "", bmin[0]["valeur"], bmax[0]["valeur"]
        elif forme == "VALEUR":
            (valeur, calcul), vmin, vmax = valeur_unique(s), "", ""
        retenues = oui or bmin + bmax
        raison = " ; ".join(dict.fromkeys(l["raison_choix"] for l in retenues))
        relire = len(lignes) > 1 or any("RELIRE" in l["verifie_par"] for l in retenues)
        retenus.append({
            "seuil": code, "culture_code": s["culture_code"], "culture": s["culture"], "indicateur": s["indicateur"],
            "variable_meteo": s["variable_meteo"], "phase": s["phase"], "phase_fin": s["phase_fin"], "niveau": s["niveau"],
            "forme": forme, "valeur": valeur, "valeur_min": vmin, "valeur_max": vmax, "unite": s["unite"],
            "base_dj": s["base_dj"], "plafond_dj": s["plafond_dj"], "mesure": s["mesure"], "conditions": s["conditions"],
            "id_seuil_retenu": " ".join(l["id_seuil"] for l in retenues),
            "id_source": " ".join(dict.fromkeys(l["id_source"] for l in retenues if l["id_source"])),
            "lignes_ecartees": " ".join(l["id_seuil"] for l in lignes if l["retenu"] == "non"),
            "raison_choix": raison + (f" ; valeur : {calcul}" if calcul and "on retient" not in raison else ""),
            "utilise_application": "oui" if any(l["utilise_application"] == "oui" for l in retenues) else "non",
            "relecture": "À RELIRE" if relire else f"vérifié ({s['verifie_par']}, {s['date_verif']})"})
    return sorted(retenus, key=lambda r: r["seuil"])


C_RETENUS = ["seuil", "culture_code", "culture", "indicateur", "variable_meteo", "phase", "phase_fin", "niveau", "forme",
             "valeur", "valeur_min", "valeur_max", "unite", "base_dj", "plafond_dj", "mesure", "conditions",
             "id_seuil_retenu", "id_source", "lignes_ecartees", "raison_choix", "utilise_application", "relecture"]


def main() -> None:
    entree, sortie = Path(sys.argv[1]), Path(sys.argv[2])
    with open(entree, encoding="utf-8-sig", newline="") as f:
        brut = list(csv.DictReader(f, delimiter=";"))

    # 1. Tableau de recherche : verifie_par complété, rien d'autre ne change.
    complet = [dict(r, verifie_par=r["verifie_par"] or VERIFIE_PAR) for r in brut]
    ecrire(sortie / "seuils_toutes_cultures.csv", complet, list(brut[0]))

    try:
        agregat_excel(complet, list(brut[0]), sortie / "seuils_toutes_cultures.xlsx")
    except ImportError:
        pass

    # 2. Sources
    sources, id_src = [], {}
    for r in brut:
        cle = (r["organisme"].strip(), r["titre_source"].strip(), r["url"].strip())
        if any(cle) and cle not in id_src:
            id_src[cle] = f"S{len(id_src) + 1:03d}"
            t = plat(r["type_source"])
            sources.append({"id_source": id_src[cle], "organisme": cle[0], "titre": cle[1], "url": cle[2],
                            "type_source": "PRIMAIRE" if t.startswith("primaire") else
                            ("CALCUL" if "calcul" in t else ("SECONDAIRE" if t.startswith("secondaire") else "")),
                            "date_consultation": r["date_consultation"]})

    # 3. Seuils et notes
    seuils, notes, compte = [], [], Counter()
    for i, r in enumerate(brut, start=2):
        code_c = CULTURES[r["culture"]]
        cle = (r["organisme"].strip(), r["titre_source"].strip(), r["url"].strip())
        src = id_src.get(cle, "")
        ind, var = indicateur_de(r["parametre"])
        chiffre = nombre(r["valeur"]) or nombre(r["valeur_min"]) or nombre(r["valeur_max"])
        commun = {"culture_code": code_c, "culture": r["culture"], "id_source": src, "citation": r["citation"],
                  "verifie_par": r["verifie_par"] or VERIFIE_PAR,
                  "date_verif": "" if "RELIRE" in r["verifie_par"] else DATE_VERIF,
                  "parametre_origine": r["parametre"], "stade_origine": r["stade"], "origine": r["origine"],
                  "ligne_v2": i}
        app = r["origine"] == "J2-retenu-application"
        raison = ("NON_SOURCEE" if r["origine"] == "J1-amorcage-non-source" else
                  "QUALITATIF" if not chiffre and (r["valeur"] or r["citation"]) and not plat(r["statut"]).startswith("non trouv") else
                  "NON_TROUVEE" if not chiffre else
                  "SANS_SOURCE" if not src and not app else "")
        if raison:
            compte[f"note {raison}"] += 1
            notes.append(dict(commun, id_note=f"N-{code_c}-{len([n for n in notes if n['culture_code'] == code_c]) + 1:02d}",
                              sujet=ind or r["parametre"], phase=phases(r["stade"], r["parametre"], ind)[0],
                              texte=" ".join(x for x in (r["valeur"], r["valeur_min"] and f"min {r['valeur_min']}",
                                                         r["valeur_max"] and f"max {r['valeur_max']}", r["unite"],
                                                         r["conditions"]) if x),
                              raison=raison, statut_origine=r["statut"]))
            continue
        ph, ph_fin = phases(r["stade"], r["parametre"], ind)
        norme, base, plafond, var, mesure, reste = unite(r["unite"], ind, var)
        if ind not in ("GEL", "FROID", "CHALEUR", "T_BASE", "T_PLAFOND", "T_OPTIMALE", "T_OPTIMALE_MIN", "T_OPTIMALE_MAX",
                       "T_SOL_SEMIS", "T_VERNALISATION", "RISQUE_MALADIE", "BESOIN_FROID"):
            var = ""
        m = re.match(r"(t_min|t_max|t_moy) [<>]", r["conditions"])   # règle de l'application : variable écrite
        if m and var:
            var = m.group(1)
        niveau = "LETAL" if re.search(r"letal|killing|mort", plat(r["parametre"] + " " + r["stade"])) else ""
        fourchette = bool(r["valeur_min"] or r["valeur_max"])
        nature = ("VALEUR_SEULE" if not fourchette else
                  "FOURCHETTE_STADE_PROCHE" if r["Nature des bornes"].startswith("Intervalle documenté") else
                  "FOURCHETTE_SOURCEE")
        conditions = re.sub(r"^[\s;]+|[\s;]+$", "", r["conditions"])
        if mesure == "" and "abri" in plat(r["stade"] + r["conditions"]):
            mesure = "ABRI"
        compte[ind or "?"] += 1
        n = len([s for s in seuils if s["culture_code"] == code_c]) + 1
        seuils.append(dict(commun, id_seuil=f"{code_c}-{n:03d}", indicateur=ind, variable_meteo=var, phase=ph,
                           phase_fin=ph_fin, niveau=niveau, valeur=r["valeur"], valeur_min=r["valeur_min"],
                           valeur_max=r["valeur_max"], unite=norme, unite_origine=reste, base_dj=base, plafond_dj=plafond, mesure=mesure,
                           conditions=conditions, statut=statut_de(r) if src else "ESTIMATION", nature_bornes=nature,
                           justification_bornes=r["Justification bornes"] if nature == "FOURCHETTE_STADE_PROCHE" else "",
                           utilise_application="oui" if r["origine"] == "J2-retenu-application" else "non"))

    ref = sortie / "referentiel"
    c_seuils = ["id_seuil", "culture_code", "culture", "indicateur", "variable_meteo", "phase", "phase_fin", "niveau",
                "valeur", "valeur_min", "valeur_max", "unite", "unite_origine", "base_dj", "plafond_dj", "mesure", "conditions", "statut",
                "nature_bornes", "justification_bornes", "id_source", "citation", "verifie_par", "date_verif",
                "utilise_application", "parametre_origine", "stade_origine", "origine", "ligne_v2",
                "seuil", "retenu", "raison_choix"]
    c_notes = ["id_note", "culture_code", "culture", "sujet", "phase", "texte", "raison", "statut_origine", "id_source",
               "citation", "verifie_par", "date_verif", "parametre_origine", "stade_origine", "origine", "ligne_v2"]
    c_src = ["id_source", "organisme", "titre", "url", "type_source", "date_consultation"]
    retenus = choisir(seuils, ref / "choix_seuils.csv")
    ecrire(ref / "seuils.csv", seuils, c_seuils)
    ecrire(ref / "seuils_retenus.csv", retenus, C_RETENUS)
    ecrire(ref / "notes.csv", notes, c_notes)
    ecrire(ref / "sources.csv", sources, c_src)

    listes = ([{"liste": "indicateur", "code": c, "description": d}
               for c, d in {c: d for _, c, _, d in INDICATEURS}.items()]
              + [{"liste": "phase", "code": p, "description": DESCRIPTION_PHASES[p]} for p in PHASES]
              + [{"liste": "statut", "code": c, "description": d} for c, d in (
                  ("CONCORDANTE", "Plusieurs sources donnent la même valeur"),
                  ("SOURCE_UNIQUE", "Une seule source trouvée"),
                  ("CONTRADICTOIRE", "Des sources donnent des valeurs différentes : voir la fourchette et la citation"),
                  ("ESTIMATION", "Valeur calculée (à partir de sources ou des données climatiques), pas publiée "
                                 "telle quelle : la méthode est dans la citation"))]
              + [{"liste": "nature_bornes", "code": c, "description": d} for c, d in (
                  ("VALEUR_SEULE", "Une valeur, pas de fourchette publiée"),
                  ("FOURCHETTE_SOURCEE", "valeur_min et valeur_max viennent de la source"),
                  ("FOURCHETTE_STADE_PROCHE", "Fourchette publiée pour un stade ou un contexte proche : voir justification_bornes"))]
              + [{"liste": "variable_meteo", "code": c, "description": d} for c, d in (
                  ("t_min", "température minimale du jour (Tn)"), ("t_max", "température maximale du jour (Tx)"),
                  ("t_moy", "température moyenne du jour"), ("t_sol", "température du sol"),
                  ("t_baie", "température de la baie (vigne)"), ("t_horaire", "température horaire (modèles de froid)"))]
              + [{"liste": "mesure", "code": c, "description": d} for c, d in (
                  ("ABRI", "température sous abri (station météo)"), ("CHAMP", "température au niveau de la culture"))]
              + [{"liste": "niveau", "code": "LETAL", "description": "mort de la plante ou de l'organe"}]
              + [{"liste": "raison (notes)", "code": c, "description": d} for c, d in (
                  ("QUALITATIF", "Information utile mais sans seuil chiffré"),
                  ("NON_SOURCEE", "Aucune source (jeu d'amorçage du prof) : ne pas utiliser dans un calcul"),
                  ("NON_TROUVEE", "Valeur cherchée mais pas trouvée"),
                  ("SANS_SOURCE", "Valeur chiffrée sans document source (surtout la fiche résumé par culture du J1) : "
                                  "à rattacher à une source avant tout usage"))])
    ecrire(ref / "listes.csv", listes, ["liste", "code", "description"])

    try:
        import pandas as pd
        with pd.ExcelWriter(ref / "referentiel_seuils.xlsx", engine="openpyxl") as x:
            for nom in ("seuils_retenus", "seuils", "sources", "notes", "listes"):
                df = pd.read_csv(ref / f"{nom}.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
                df.to_excel(x, sheet_name=nom, index=False)
                feuille = x.sheets[nom]
                feuille.freeze_panes = "B2"
                feuille.auto_filter.ref = feuille.dimensions
                for col in feuille.columns:
                    feuille.column_dimensions[col[0].column_letter].width = min(
                        45, max(10, *(len(str(c.value or "")) for c in col[:60])))
    except ImportError:
        print("pandas/openpyxl absents : pas de fichier Excel")
    print(f"{len(seuils)} lignes de seuils, {len(retenus)} seuils retenus, {len(notes)} notes, {len(sources)} sources")
    print(dict(compte))


if __name__ == "__main__":
    main()
