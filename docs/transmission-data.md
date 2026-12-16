# Transmission à DATA : bilan de qualité des séries climatiques (plan 2.6)

Du pôle DEV (Jimmy-Data) au pôle DATA, le 28/11/2026. Le contrat (§5) prévoit que DATA décide de
l'exploitabilité à partir du bilan E3. Voici ce bilan et les **trois décisions** qui vous reviennent.

## Ce qui est livré

| Fichier (dans `JIMMY_DATA_HOTE`, ici `F:/jimmy-data`) | Contenu |
|---|---|
| `export/bilan_completude.csv` | E3, 281 073 lignes : point × simulation × période de `dim_horizon`, 19 simulations |
| `export/comparaison_sources_1991_2020.csv` | Moyennes 1991-2020 de chaque modèle sur les 507 communes du 77, et écarts à DRIAS |
| `reference/<SOURCE>/commune_point.csv` | E2 : point de chaque commune du 77, pour chaque source |
| API `http://127.0.0.1:8200/bilans?source=…&modele=…&scenario=…` | Même bilan, filtrable par point et par période |

Format E3 : `id_point;source;modele;scenario;periode;n_attendues;n_presentes;n_doublons;n_hors_plage;t_dates;t_t_min;t_t_max;t_t_moy;t_precip;n_incoherences;commentaire`.
Les valeurs des sources ne sont **jamais corrigées** : les incohérences sont comptées et décrites,
avec les 20 premières dates dans `commentaire`.

## Couverture

| Source | Simulations | Zone | Séries | Lecture (seuils 93 % / 86 %) |
|---|---|---|---|---|
| NEX-GDDP-CMIP6 | 5 modèles × SSP245 / SSP585 | France, 2 059 points | 1990-2100 | 100 % CALCULABLE, 0 incohérence |
| DRIAS-2020 | CNRM-CM5 / ALADIN63 × RCP4.5 / RCP8.5 | 77 | historique + RCP | 100 % CALCULABLE, 0 incohérence |
| Open-Meteo | 7 modèles HighResMIP | 77, 89 points | jusqu'en 2050 | CALCULABLE, sauf EC_Earth3P_HR (décision 2) |

Les périodes évaluées sont les 13 horizons de `dim_horizon`, de 1991-2020 à 2046-2050.

## Décisions demandées à DATA

**1. Open-Meteo FGOALS_f3_H : le garder ou l'écarter des synthèses ?**
3 688 jours incohérents (0,19 %), surtout de mai à juillet, dont 588 jours où `t_min > t_max`.
Écart médian 0,3 °C, au plus 1,9 °C. Cause : la correction de biais est appliquée à chaque variable
séparément. Ses moyennes 1991-2020 restent proches de DRIAS (t_moy -0,19 °C).
*Proposition DEV :* le garder, et signaler les jours concernés au moteur, qui les traite comme manquants.

**2. Open-Meteo EC_Earth3P_HR : comment traiter 2041-2050 ?**
La série s'arrête au 2050-01-01. Sur ses 89 points : 2041-2050 est AVEC_RESERVE (90,5 %),
et 2046-2050 est NON_EVALUABLE (81,9 %).
*Proposition DEV :* l'exclure de l'horizon 2050, et le garder pour les horizons antérieurs.

**3. NEX-GDDP EC-Earth3 : accepter un écart de +1,34 °C à DRIAS sur 1991-2020 ?**
NEX dans son ensemble est plus chaud (+0,68 °C de t_moy, +1,1 °C de t_max) et plus sec (-58 mm/an)
que DRIAS sur le 77. EC-Earth3 est le seul modèle au-delà de 1 °C (t_max +1,74 °C). Pour un calcul en
degrés-jours, cela avance les stades.
*Proposition DEV :* garder EC-Earth3, ne comparer des résultats qu'au sein d'une même source (R8),
et mentionner l'écart dans le badge de fiabilité (story 1.5).

## Écarts 1991-2020 par modèle (moyenne des 507 communes du 77, référence DRIAS)

| Source | Modèle | t_moy (°C) | Écart t_moy | Écart t_max | Précip. (mm/an) | Écart précip. |
|---|---|---|---|---|---|---|
| DRIAS | CNRM-CM5 / ALADIN63 | 11,32 | 0 | 0 | 702 | 0 |
| NEX_GDDP | CNRM-CM6-1 | 11,83 | +0,51 | +0,94 | 642 | -60 |
| NEX_GDDP | **EC-Earth3** | 12,66 | **+1,34** | **+1,74** | 652 | -50 |
| NEX_GDDP | IPSL-CM6A-LR | 11,95 | +0,63 | +1,08 | 633 | -69 |
| NEX_GDDP | MPI-ESM1-2-HR | 11,62 | +0,30 | +0,73 | 644 | -58 |
| NEX_GDDP | MRI-ESM2-0 | 11,92 | +0,60 | +1,06 | 650 | -52 |
| OPEN_METEO | CMCC_CM2_VHR4 | 11,51 | +0,19 | +0,39 | 709 | +7 |
| OPEN_METEO | EC_Earth3P_HR | 11,29 | -0,03 | +0,08 | 730 | +28 |
| OPEN_METEO | FGOALS_f3_H | 11,13 | -0,19 | -0,02 | 688 | -14 |
| OPEN_METEO | HiRAM_SIT_HR | 11,20 | -0,12 | -0,02 | 743 | +41 |
| OPEN_METEO | MPI_ESM1_2_XR | 11,39 | +0,07 | +0,17 | 716 | +14 |
| OPEN_METEO | MRI_AGCM3_2_S | 11,30 | -0,02 | +0,12 | 719 | +17 |
| OPEN_METEO | NICAM16_8S | 11,28 | -0,04 | +0,08 | 747 | +45 |

DRIAS n'est qu'un seul modèle : la référence a elle aussi son incertitude.

## Anomalies sans décision à prendre

- DRIAS : 11 jours où `t_moy` dépasse `t_max` de 1e-5 °C, par bruit de stockage float32. Sous la tolérance de 0,01 °C, ils ne sont pas comptés.
- Open-Meteo EC_Earth3P_HR, MRI, NICAM et CMCC : 1 à 237 jours (≤ 0,012 %) avec un écart de 0,1 à 0,4 °C, dû à l'arrondi au dixième de l'API.
- Aucune valeur hors [-60 ; 60] °C ni au-dessus de 500 mm/jour : pas d'erreur d'unité.

## Réponse attendue

Pour chaque décision : garder, écarter, ou garder avec réserve. La réponse est notée dans
`docs/plans-action.md` (table des décisions), puis appliquée au chargement E3 en base (plan 3).

## Réponses de DATA (ajout du 09/12/2026)

Notées dans `docs/conception/points-ouverts.md` du dépôt de l'application (branche `dev`), §3 et décisions figées :

| Décision | Réponse | Où c'est appliqué |
|---|---|---|
| 1. FGOALS_f3_H (D1) | **Gardé.** Les jours incohérents sont traités comme manquants | note de conception §6, tests T10 |
| 2. EC_Earth3P_HR 2041-2050 (D2, D7) | Une simulation dont la complétude sur un horizon est sous 93 % (`horizon_vote_min`) **ne vote pas** pour cet horizon (`NON_EVALUABLE`). Fin de série au 01/01/2050 vérifiée sur les séries le 04/12 | note §5.3 et §7, `02_donnees_reference.sql` |
| 3. NEX EC-Earth3 (D3) | **Gardé** ; on ne compare des résultats qu'au sein d'une même source (R8) | règle R8 |

Pour le MVP, seul Open-Meteo est retenu (D5) : NEX et DRIAS restent en exploration (`retenu = false`).

Depuis cette note, la France entière a été couverte pour les 3 sources (plans 1.10 à 1.12 de `plans-action.md`) :
les chiffres de couverture ci-dessus, faits sur le 77, restent ceux de la comparaison des sources.
