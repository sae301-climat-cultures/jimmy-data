# Seuils de toutes les cultures (J1 + J2)

Tableau qui regroupe tous les seuils de cultures relevés pendant la SAÉ 3.01, fusionné le 09/12/2026.
Une ligne = une valeur. 372 lignes, 10 cultures.

- `seuils_toutes_cultures.xlsx` : onglets Lisez-moi, Resume, Tous les seuils, puis un onglet par culture (filtres activés).
- `seuils_toutes_cultures.csv` : le même contenu (séparateur `;`, UTF-8 avec BOM pour Excel).

## Colonne `origine`

| Origine | Fichier source |
|---|---|
| `J2-retenu-application` | `sae301-climat-cultures/sql/04_referentiel_candidat.sql` (branche `dev`) : ce que l'application utilise |
| `J2-valeurs-sourcees` | `docs/referentiel/valeurs_par_stade_sourcees.csv` (ce dépôt) |
| `J1-seuils` | `SAE301-J1/livrables/data/source_seuil-v1.csv` |
| `J1-fiche-culture` | `SAE301-J1/livrables/data/referentiel-cultures-v1.csv`, une ligne par colonne remplie |
| `J1-amorcage-non-source` | `SAE301-J1/livrables/data/amorcage-hors-socle.csv` : valeurs d'amorçage du prof, **non sourcées, à ne pas utiliser dans un calcul** |

`aussi_dans` : la même valeur, de la même source (URL), pour la même culture, figure aussi dans ces autres fichiers (29 lignes, 13 valeurs).

Ce tableau est un document de consultation. Il ne remplace ni ne modifie le référentiel : la référence reste
`valeurs_par_stade_sourcees.csv` et le SQL de l'application.

## Régénérer

Depuis la racine du dépôt, avec le venv :

```
python outils/fusion_seuils.py --j1 <SAE301-J1>/livrables/data --app <sae301-climat-cultures sur dev>
```
