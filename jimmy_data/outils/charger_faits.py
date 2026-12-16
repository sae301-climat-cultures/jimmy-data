"""Assemble le script psql qui charge les faits précalculés (décision D16 du 04/12/2026).

Insère un `\\copy` par fichier CSV de `jimmy_data.precalcul` à l'emplacement `-- @@COPY@@` de
`sql/20_charger_faits.sql` (dépôt application), puis écrit le script complet. On l'exécute ensuite avec psql,
en local ou vers AlwaysData :

    python -m jimmy_data.outils.charger_faits --sql F:/sae301/Depot/sae301-climat-cultures/sql/20_charger_faits.sql \\
        --faits F:/jimmy-data/export/precalcul/OPEN_METEO/HIGHRESMIP --sortie charger.sql
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f charger.sql
"""
from __future__ import annotations

import argparse
from pathlib import Path

TABLES = {"fact_indicateur": "stg_indicateur", "fact_semis": "stg_semis", "fact_stade": "stg_stade",
          "completude": "stg_completude", "fact_resume_climat": "stg_resume"}


def script(sql: str, faits: Path, source: str, scenario: str) -> str:
    if "-- @@COPY@@" not in sql:
        raise ValueError("marque -- @@COPY@@ absente du script SQL")
    copies = []
    for dossier, table in TABLES.items():
        for f in sorted((faits / dossier).glob("*.csv")):
            chemin = f.resolve().as_posix().replace("'", "''")
            copies.append(f"\\copy {table} FROM '{chemin}' WITH (FORMAT csv, HEADER true, DELIMITER ';')")
    if not copies:
        raise FileNotFoundError(f"aucun CSV dans {faits}")
    entete = f"\\set source '{source}'\n\\set scenario '{scenario}'\n"
    return entete + sql.replace("-- @@COPY@@", "\n".join(copies))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sql", required=True, help="sql/20_charger_faits.sql du dépôt application")
    ap.add_argument("--faits", required=True, help="dossier de sortie de jimmy_data.precalcul")
    ap.add_argument("--source", default="OPEN_METEO")
    ap.add_argument("--scenario", default="HIGHRESMIP")
    ap.add_argument("--sortie", default="charger_faits.sql")
    a = ap.parse_args()
    texte = script(Path(a.sql).read_text(encoding="utf-8"), Path(a.faits), a.source, a.scenario)
    Path(a.sortie).write_text(texte, encoding="utf-8", newline="\n")
    print(f"script écrit : {a.sortie}")


if __name__ == "__main__":
    main()
