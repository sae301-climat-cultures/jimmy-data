# Données attendues par l'application, et ce que le pipeline fournit

Relevé du 30/11/2026. Sources : `sql/01_schema.sql` et `02_donnees_reference.sql` (dépôt de l'application),
`contratInterface.md`, `noteConception.md`, `architecture.md` (branche `feature/j2-conception`) et backlog J2.
Périmètre : l'extraction des données. Le chargement en base et l'application ne sont pas traités ici.

## 1. Tables et flux alimentés par le pipeline

| Besoin | Fourni par | État |
|---|---|---|
| `dim_point_grille` | `reference/<SOURCE>/france/point_grille.csv` (E2) | ✅ (altitude vide pour DRIAS et NEX, autorisée par le schéma). Limite Open-Meteo : voir §4 |
| `dim_commune`, `rattachement_commune` | `reference/<SOURCE>/france/commune_point.csv` (E2) | ✅ 34 746 communes, 96 départements, 3 sources. Aucun point orphelin, identifiants ≤ 20 caractères, aucun partagé entre sources |
| Séries E1 : `t_min`, `t_max`, `t_moy`, `precip`, du 1990-07-01 au 2050-12-31 | `series/`, API `/series` | ✅ NEX et DRIAS (jusqu'en 2100), Open-Meteo 44 793 séries ; EC_Earth3P_HR s'arrête au 2050-01-01 |
| Bilan E3 | `bilans/`, `export/bilan_completude.csv` | ✅ Incohérences Open-Meteo sur la France à expliquer (`plans-action.md`, plan 2) |
| `dim_modele` : `source_donnees`, `code_api`, `scenario`, `institut`, `resolution_km` | `reference/modeles.csv` (`exporter_catalogue`) | ✅ 69 simulations : 7 Open-Meteo, 60 NEX, 2 DRIAS. **`HadGEM3-GC31-MM` SSP245 est incomplète** (s'arrête au 2009-12-30, `couvre_2050 = non`) : à ne pas retenir. `retenu` reste au choix de DATA |
| Contours des communes (carte, story 1.2) | `reference/contours/communes_<dept>.geojson` (`exporter_contours`) | ✅ 34 746 communes, 96 fichiers, 29 Mo. IGN Admin Express 2026 simplifié à 100 m, **licence ODbL : source à citer sur la carte** |

Hors pipeline : `dim_horizon` et `param_calcul` (données par le SQL), `dim_culture`, `dim_stade`, `regle_stade`,
`profil_score` (référentiel, DATA), `fact_*` et `completude` (moteur de calcul).

## 2. Données de calibration et de bilan hydrique (ajoutées le 30/11/2026)

| Donnée | Pour quoi | Fourni par | Contenu et limites |
|---|---|---|---|
| Réserve utile en eau des sols | Bilan hydrique, T31 (note §9.2) | `reference/sol/reserve_utile_commune.csv` et `reserve_utile_point_<SOURCE>.csv` (`exporter_sols`) | 34 746 communes, **360 sans valeur : toute la Corse**. Carte à 90 m en mm (Román Dobarco et al., doi:10.15454/9IRARJ, Licence Ouverte 2.0), préférée à la carte par classes de la conception (BDGSF, doi:10.15454/JPB9RB, téléchargée dans `brut/sol/`, non exploitée). **Moyenne sur tous les sols**, pas sur les seuls sols agricoles : il manque une carte d'occupation des sols |
| Climat observé | Calibration, T19 et T32 (note §5.4) | `observations/` (`importer_safran`) et `reference/SAFRAN/france/commune_point.csv` | SAFRAN (Météo-France, « SIM quotidienne », Licence Ouverte 2.0) : 9 892 points, 1990-2025. Stockage séparé des projections. Bilan : `observations/export/bilan_completude.csv` ; périodes jusqu'à 2025 complètes, 0,36 à 0,40 % de jours incohérents. La documentation donne des fenêtres horaires différentes pour min, max et moyenne (cause probable, non vérifiée jour par jour). Même grille que DRIAS à 70 m près, mais **identifiants différents pour la plupart** : apparier par la commune ou la distance |
| Rendements départementaux | Calibration, T19 et T32 | `reference/rendements/rendements_departement.csv` (`exporter_rendements`) | Agreste SAA : blé tendre d'hiver, maïs grain, colza, tournesol, 95 départements (pas Paris), **2010-2025 seulement**, 2025 provisoire. La ligne `MAIS_GRAIN` (irrigué + non irrigué) est calculée ; elle concorde avec le classeur (total moins semences) |

Sources à citer : « Source : Météo-France » ; « Agreste - Statistique agricole annuelle - SSP / Ministère en charge de
l'agriculture ».

### Ce qui n'est pas extrait

| Donnée | Pour quoi | Remarque |
|---|---|---|
| Référentiel des cultures | Verdict, fiche culture | Hors pipeline (DATA). Référentiel **candidat** généré par `preparer_referentiel` (16 règles relues, toutes `est_test`) : ne bloque plus le moteur (09/12/2026) |
| Rendements avant 2010 | Calibration sur la référence 1991-2020 | Pas dans Agreste ; le calage utilise Schauberger et al. (`brut/rendements_schauberger/`, version RAW), trous comblés par Agreste (voir `plan-calage-seuils-par-stade.md`) |
| Occupation des sols (terres agricoles) | Réserve utile des seuls sols agricoles | CORINE Land Cover, à évaluer |
| Vent et rayonnement infrarouge | Gel radiatif (note §9.1, une piste) | NEX-GDDP (`sfcWind`, `rlds`), optionnel. SAFRAN brut les contient pour le passé |
| Autres modèles DRIAS, RCP2.6 | Comparaison des scénarios, 6.6 (après MVP) | Optionnel : référence ALADIN63 seule, décidé le 28/11 |

### Licences NEX à clarifier avant publication

Les 23 296 fichiers NetCDF lus (un des deux morceaux de découpe) annoncent le plus souvent CC-BY-SA 4.0 (trois sur
quatre) ou CC-BY 4.0 (CC0 pour une partie de GISS-E2-1-G). La fiche AWS du jeu NEX-GDDP-CMIP6 annonce CC0 pour tout
depuis septembre 2022.

## 3. À trancher

- **Résumé climatique (story 3.3, MVP)** : jours de gel, de forte chaleur, cumul de pluie. Les séries suffisent
  pour le calculer, mais aucune table du schéma ne le stocke. Qui le produit, et où est-il rangé ?

## 4. Limite Open-Meteo : un point ne vaut pas la même température partout

Pour un même point, l'API renvoie des températures et des altitudes différentes selon les coordonnées demandées.
Or on stocke une série par point. Mesure du 30/11/2026, sur une seule journée (2020-01-01) et un seul modèle
(MRI_AGCM3_2_S), à partir des réponses du rattachement, une par commune :

| Écart de `t_moy` | Points concernés (entre leurs communes) | Communes éloignées d'autant de la médiane de leur point |
|---|---|---|
| plus de 0,5 °C | 2 625 sur 6 399 | 3 541 sur 34 746 |
| plus de 1 °C | 1 239 | 1 314 |
| plus de 2 °C | 475 | 335 |

Le pire point (`P_45.40_6.30`) va de 8,8 °C d'écart entre ses communes. La documentation de l'API l'explique :
la maille est choisie selon l'altitude des coordonnées demandées (`cell_selection=land`) et la température est
ajustée sur un modèle de terrain à 90 m. À décider avec DATA : garder une série par
point en l'affichant comme limite, ou télécharger plusieurs séries par point selon l'altitude.
