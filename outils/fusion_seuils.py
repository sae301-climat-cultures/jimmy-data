"""Fusionne tous les seuils de cultures trouvés (J1 et J2) en un seul tableau : CSV + Excel.

Sources :
  J1-seuils      SAE301-J1/livrables/data/source_seuil-v1.csv           (un seuil sourcé par ligne)
  J1-fiche       SAE301-J1/livrables/data/referentiel-cultures-v1.csv   (une ligne par culture, dépliée)
  J1-amorcage    SAE301-J1/livrables/data/amorcage-hors-socle.csv       (valeurs du prof, NON sourcées)
  J2-sources     jimmy-data docs/referentiel/valeurs_par_stade_sourcees.csv
  J2-retenu      climat-cultures sql/04_referentiel_candidat.sql        (ce que l'application utilise)

Usage (depuis la racine de jimmy-data) :
  python outils/fusion_seuils.py --j1 F:/sae301/SAE301-J1/livrables/data \
      --app F:/sae301/Depot/sae301-climat-cultures [--sortie docs/seuils-toutes-cultures]
"""
import argparse, re, sys
from pathlib import Path
import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--j1", required=True, type=Path, help="dossier livrables/data du J1")
ap.add_argument("--app", required=True, type=Path, help="racine du dépôt climat-cultures (branche dev)")
ap.add_argument("--sortie", type=Path, default=RACINE / "docs/seuils-toutes-cultures")
args = ap.parse_args()
J1 = args.j1
J2CSV = RACINE / "docs/referentiel/valeurs_par_stade_sourcees.csv"
SQL = args.app / "sql/04_referentiel_candidat.sql"
SORTIE = args.sortie

CULTURES = {"ble": "Blé tendre d'hiver", "mais": "Maïs grain", "colza": "Colza d'hiver", "tournesol": "Tournesol",
            "orge": "Orge d'hiver", "vigne": "Vigne (raisin de cuve)", "olivier": "Olivier", "soja": "Soja",
            "betterave": "Betterave sucrière", "pomme": "Pomme de terre"}


def culture(nom):
    n = str(nom).lower().replace("é", "e").replace("ï", "i")
    for k, v in CULTURES.items():
        if n.startswith(k):
            return v
    return str(nom)


COLS = ["culture", "stade", "parametre", "valeur", "valeur_min", "valeur_max", "unite", "conditions", "statut",
        "organisme", "titre_source", "url", "type_source", "citation", "date_consultation", "verifie_par", "origine",
        "fichier_origine"]
lignes = []


def ajoute(**k):
    lignes.append({c: k.get(c, "") for c in COLS})


# --- J1 : seuils sourcés
for r in pd.read_csv(J1 / "source_seuil-v1.csv", dtype=str, keep_default_na=False).to_dict("records"):
    ajoute(culture=culture(r["culture"]), stade=r["stade"], parametre=r["code_seuil"], valeur=r["valeur"],
           valeur_min=r["valeur_min"], valeur_max=r["valeur_max"], unite=r["unite"], conditions=r["fenetre"],
           statut=r["statut"], organisme=r["source_organisme"], titre_source=r["source_titre"], url=r["url"],
           type_source=r["type_source"], citation=r["extrait"], date_consultation=r["date_consultee"],
           verifie_par=r["verifie_par"], origine="J1-seuils", fichier_origine="J1 source_seuil-v1.csv")

# --- J1 : fiche par culture, dépliée en une ligne par valeur
FICHE = {"t_base_c": ("t_base", "°C", ""), "plafond_gdd_c": ("t_plafond_degres_jours", "°C", ""),
         "gdd_maturite_cj": ("degres_jours_maturite", "°C·j", ""), "indice_bioclim": ("indice_bioclimatique", "", ""),
         "seuil_indice_min": ("indice_bioclimatique_min", "", ""), "seuil_gel_c": ("gel", "°C", "stade_gel"),
         "seuil_gel_letal_c": ("gel_letal", "°C", ""), "seuil_stress_thermique_c": ("stress_thermique", "°C", "fenetre_stress"),
         "besoin_eau_mm": ("besoin_eau", "mm", ""), "t_opt_min_c": ("t_optimale_min", "°C", ""),
         "t_opt_max_c": ("t_optimale_max", "°C", ""), "vernalisation_jours": ("vernalisation", "jours", ""),
         "semis": ("periode_semis", "", ""), "recolte": ("periode_recolte", "", "")}
for r in pd.read_csv(J1 / "referentiel-cultures-v1.csv", dtype=str, keep_default_na=False).to_dict("records"):
    for col, (param, unite, cond) in FICHE.items():
        if r[col].strip():
            ajoute(culture=culture(r["nom"]), stade=r[cond] if cond else "", parametre=param, valeur=r[col],
                   unite=unite, statut=f"confiance {r['niveau_confiance']}", citation=r["statut_global"],
                   origine="J1-fiche-culture", fichier_origine="J1 referentiel-cultures-v1.csv")

# --- J1 : valeurs d'amorçage du prof, NON sourcées (colza, soja, betterave, pomme de terre)
for r in pd.read_csv(J1 / "amorcage-hors-socle.csv", dtype=str, keep_default_na=False).to_dict("records"):
    for col, (param, unite, _) in FICHE.items():
        if col in r and r[col].strip():
            ajoute(culture=culture(r["nom"]), parametre=param, valeur=r[col], unite=unite, statut=r["statut"],
                   citation=r["origine"], type_source="non sourcée", origine="J1-amorcage-non-source",
                   fichier_origine="J1 amorcage-hors-socle.csv")

# --- J2 : valeurs par stade sourcées
for r in pd.read_csv(J2CSV, sep=";", dtype=str, keep_default_na=False).to_dict("records"):
    ajoute(culture=culture(r["culture"]), stade=r["stade"], parametre=r["variable"], valeur_min=r["valeur_min"],
           valeur_max=r["valeur_max"], unite=r["unite"], conditions=r["conditions"], statut=r["mode_lecture"],
           organisme=r["organisme"], titre_source=r["titre"], url=r["source_url"], type_source=r["source_type"],
           citation=r["citation"], date_consultation=r["date_consultation"], verifie_par=r["verifie_par"],
           origine="J2-valeurs-sourcees", fichier_origine="jimmy-data valeurs_par_stade_sourcees.csv")


# --- J2 : référentiel retenu (SQL)
def decoupe(s):
    """Découpe le contenu d'un tuple SQL aux virgules de premier niveau."""
    out, cur, prof, guill, i = [], "", 0, False, 0
    while i < len(s):
        c = s[i]
        if prof > 0:                                   # sous-requête : recopiée telle quelle
            cur += c
            if c == "'":
                guill = not guill
            elif not guill and c in "()":
                prof += 1 if c == "(" else -1
        elif guill:
            if c == "'" and i + 1 < len(s) and s[i + 1] == "'":
                cur += "'"; i += 2; continue
            if c == "'":
                guill = False
            else:
                cur += c
        elif c == "'":
            guill = True
        elif c == "(":
            prof += 1; cur += c
        elif c == ")":
            prof -= 1; cur += c
        elif c == "," and prof == 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += c
        i += 1
    out.append(cur.strip())
    return out


stades = {}
for l in SQL.read_text(encoding="utf-8").splitlines():
    m = re.match(r"INSERT INTO (\w+) \(([^)]*)\) VALUES \((.*)\);$", l)
    if not m:
        continue
    table, cols, vals = m.group(1), [c.strip() for c in m.group(2).split(",")], decoupe(m.group(3))
    if len(cols) != len(vals):
        sys.exit(f"SQL mal découpé : {l[:120]}")
    r = {c: ("" if v == "NULL" else v) for c, v in zip(cols, vals)}
    commun = dict(origine="J2-retenu-application", fichier_origine="climat-cultures sql/04_referentiel_candidat.sql",
                  titre_source=r.get("source_ref", ""), url=r.get("source_url", ""), type_source=r.get("source_type", ""),
                  verifie_par=r.get("verifie_par", ""), date_consultation=r.get("date_verif", ""))
    if table == "dim_culture":
        cu = culture(r["nom"])
        for p, u in [("t_base", "°C"), ("t_plafond", "°C"), ("semis_min", "jour de l'année"),
                     ("semis_max", "jour de l'année"), ("duree_max_cycle", "jours")]:
            ajoute(culture=cu, parametre=p, valeur=r[p], unite=u, conditions=f"méthode {r['methode_dj']}",
                   statut=r["methode_obtention"], **commun)
    elif table == "dim_stade":
        cu = culture(re.search(r"nom = '((?:[^']|'')*)'", r["id_culture"]).group(1))
        stades[(cu, r["ordre"])] = r["nom_stade"]
        ajoute(culture=cu, stade=r["nom_stade"], parametre="degres_jours_passage", valeur=r["dj_passage"], unite="°C·j",
               conditions=f"BBCH {r['bbch_debut']}-{r['bbch_fin']}", statut=r["methode_obtention"], **commun)
    elif table == "regle_stade":
        mm = re.search(r"c\.nom = '((?:[^']|'')*)' AND s\.ordre = (\d+)", r["id_stade"])
        cu, ordre = culture(mm.group(1)), mm.group(2)
        cond = (f"{r['variable']} {r['comparateur']} {r['seuil_jour']} ; {r['agregat']} {r['sens']} {r['seuil_stade']}"
                f" ; éliminatoire {r['eliminatoire']} ; marges {r['type_marge']} {r['m_risque']}/{r['m_critique']}/{r['m_letal']}")
        jour = r["seuil_jour"] != ""
        unite = ("°C" if r["variable"].startswith("t_") else r["variable"]) if jour else \
            {"duree_cycle": "jours", "satisfaction_eau": "ETR/ETM"}.get(r["agregat"], r["agregat"])
        ajoute(culture=cu, stade=stades.get((cu, ordre), f"stade {ordre}"), parametre=f"{r['code']} ({r['famille']})",
               valeur=r["seuil_jour"] if jour else r["seuil_stade"], unite=unite, conditions=cond,
               statut=r["statut_source"], citation=r["source_ref"], **{**commun, "titre_source": ""})

df = pd.DataFrame(lignes, columns=COLS)
for c in ["valeur", "valeur_min", "valeur_max"]:
    df[c] = df[c].astype(str).str.strip().str.replace(",", ".", regex=False)


# Doublons : même culture, même source (URL) et mêmes valeurs, trouvés dans plusieurs fichiers d'origine
def cle(r):
    vals = "|".join(v for v in (r["valeur"], r["valeur_min"], r["valeur_max"]) if v)
    url = re.sub(r"^https?://(www\.)?", "", str(r["url"])).rstrip("/").lower()
    return f"{r['culture']}#{url}#{vals}" if url and vals else ""


df["_cle"] = df.apply(cle, axis=1)
groupes = df[df["_cle"] != ""].groupby("_cle")["origine"].agg(lambda s: sorted(set(s)))
multi = {k: v for k, v in groupes.items() if len(v) > 1}
df["aussi_dans"] = df.apply(lambda r: ", ".join(o for o in multi.get(r["_cle"], []) if o != r["origine"]), axis=1)
df = df.drop(columns="_cle")
ordre_orig = {"J2-retenu-application": 0, "J2-valeurs-sourcees": 1, "J1-seuils": 2, "J1-fiche-culture": 3,
              "J1-amorcage-non-source": 4}
df = df.sort_values(["culture", "parametre", "stade"], key=lambda s: s.str.lower()).sort_values(
    "origine", key=lambda s: s.map(ordre_orig), kind="stable").sort_values("culture", kind="stable")
df = df[["culture", "origine", "stade", "parametre", "valeur", "valeur_min", "valeur_max", "unite", "conditions",
         "statut", "aussi_dans", "organisme", "titre_source", "url", "type_source", "citation", "date_consultation",
         "verifie_par", "fichier_origine"]]

SORTIE.mkdir(parents=True, exist_ok=True)
df.to_csv(SORTIE / "seuils_toutes_cultures.csv", sep=";", index=False, encoding="utf-8-sig")

resume = df.pivot_table(index="culture", columns="origine", values="parametre", aggfunc="count", fill_value=0)
resume["total"] = resume.sum(axis=1)
lisez = pd.DataFrame({"Lisez-moi": [
    "Tous les seuils de cultures trouvés pendant la SAÉ 3.01, fusionnés le 09/12/2026. Une ligne = une valeur.",
    "origine J2-retenu-application : ce que l'application utilise (sql/04_referentiel_candidat.sql, 16 règles, toutes est_test).",
    "origine J2-valeurs-sourcees : valeurs par stade relevées au J2 (jimmy-data, docs/referentiel/valeurs_par_stade_sourcees.csv).",
    "origine J1-seuils : seuils sourcés du J1 (source_seuil-v1.csv).",
    "origine J1-fiche-culture : fiche par culture du J1 (referentiel-cultures-v1.csv), une ligne par colonne remplie.",
    "origine J1-amorcage-non-source : valeurs d'amorçage du prof pour colza, soja, betterave, pomme de terre. NON SOURCÉES : ne pas utiliser dans un calcul.",
    "aussi_dans : la même valeur, de la même source (URL), pour la même culture, figure aussi dans ces autres fichiers.",
    "Pour les règles retenues, 'valeur' est le seuil du jour ; 'conditions' donne la règle complète (agrégat, sens, marges).",
    "Le détail des choix pour le blé est dans plan-calage-seuils-par-stade.md et verification-referentiel-cultures.md.",
]})
with pd.ExcelWriter(SORTIE / "seuils_toutes_cultures.xlsx", engine="openpyxl") as xw:
    lisez.to_excel(xw, sheet_name="Lisez-moi", index=False)
    resume.to_excel(xw, sheet_name="Resume")
    df.to_excel(xw, sheet_name="Tous les seuils", index=False)
    for cu, sous in df.groupby("culture"):
        sous.to_excel(xw, sheet_name=re.sub(r"[\[\]:*?/\\']", "", cu)[:31], index=False)
    for ws in xw.book.worksheets:
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            larg = max(len(str(c.value or "")) for c in list(col)[:200])
            ws.column_dimensions[col[0].column_letter].width = min(max(10, larg + 2), 60)
print(resume.to_string())
print(f"\n{len(df)} lignes ; {sum(df['aussi_dans'] != '')} lignes ont un doublon dans un autre fichier ({len(multi)} valeurs)")
