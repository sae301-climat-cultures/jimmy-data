# Plans d'action — FLORA2050 (SAÉ 3.01, FA2)

État au 04/12/2026 au soir, relu le 09/12/2026 (plans 1 à 5 faits pour le MVP ; détail de l'application dans
`sae301-climat-cultures`, `docs/conception/avancement-j2.md` et `points-ouverts.md` sur `dev`).
Les numéros T.. et les stories renvoient au backlog J2 (`sae301-climat-cultures`, branche `feature/j2-backlog`).
Légende : ✅ fait · 🟡 codé, pas encore validé sur des données réelles · 🔴 à faire · ⛔ bloqué.

## Vue d'ensemble

| # | Plan | Où | État | Ce qui bloque |
|---|---|---|---|---|
| 1 | Pipeline d'extraction (3 sources) | `sae301-flora-data` | ✅ | Les 3 sources sur toute la France : Open-Meteo 7 modèles, NEX 30 modèles (59 simulations), DRIAS ALADIN63 (RCP4.5/8.5). Bilans faits |
| 2 | Contrôle qualité des données | `sae301-flora-data` | ✅ | DATA a répondu aux 3 décisions (D1, D2, D3 de `points-ouverts.md`) |
| 3 | Base de données et rattachement | `sae301-climat-cultures` / `dev` | ✅ | Fusion dans `dev` faite le 04/12 (D20) ; contrat figé `contrat-v1` (A4) ; v1.1 proposée, pas validée |
| 4 | Moteur phénologique et précalcul | `sae301-flora-data` (`flora_data/moteur.py`, `precalcul.py`) | ✅ | Précalcul France fait le 04/12 (7 modèles, 6 399 points, 6 périodes) ; référentiel candidat 16 règles, toutes `est_test` |
| 5 | Application web | `sae301-climat-cultures` / `dev` | ✅ MVP | 5 pages, comptes et favoris ; base France chargée en local (3,9 Go) |
| 6 | Conteneurs et hébergement | les deux dépôts | 🟡 | E1 rectifiée le 10/12 : application et base sur AlwaysData, seule l'API FLORA-Data en local |
| 7 | Organisation du code entre les PC et l'équipe | Forgejo / GitHub | ✅ / 🔴 | GitHub de l'équipe seulement sur demande (D20) ; `feat/pipeline-donnees-reelles` fusionnée dans `main` le 09/12 |

Chemin critique du MVP : **1 → 2 → 3 → 4 → 5**. Le plan 6 peut avancer en parallèle.

---

## Plan 1 — Pipeline d'extraction

Objectif : pour chaque source, des séries E1 du 77 (puis de la France) dans le stockage Parquet, servies par l'API.
Réalisé le 27/11/2026 sur le PC fixe, données dans `F:/flora-data` (`FLORA_DATA_HOTE`, 872 Go libres).

| Étape | Source | Commande (conteneur `outils`) | État | Résultat |
|---|---|---|---|---|
| 1.1 | — | `docker compose up -d --build` | ✅ | `/sante` répond |
| 1.2 | NEX-GDDP | `telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77`, puis `--debut 2050 --fin 2050 --zone france` | ✅ | 77 : 30 points, 2 ans en 2 min 54 s. France : les 2 morceaux de longitude sont acceptés après correction (voir plus bas) ; 2 059 points, **16 Mo de brut par an**, valeurs identiques à l'import 77 au même point |
| 1.3 | NEX-GDDP | `telecharger_nex --modeles MRI-ESM2-0 CNRM-CM6-1 IPSL-CM6A-LR EC-Earth3 MPI-ESM1-2-HR --scenarios ssp245 ssp585 --debut 1990 --fin 2100 --zone 77 --paralleles 6` | ✅ | **10 simulations** × 30 points, 1990-2100 (40 542 jours), calendrier standard, 0 jour écarté ; ~10 à 20 min chacune ; `/simulations` les liste. 322 Mo de séries + 209 Mo de brut pour le 77 |
| 1.4 | Open-Meteo | `verifier_couverture` (T14) | ✅ | 6 modèles jusqu'au 2050-12-31 ; **EC_Earth3P_HR s'arrête au 2050-01-01** → `FIN_MODELE` dans `open_meteo.py` |
| 1.5 | Open-Meteo | `rattacher_communes --source OPEN_METEO --dept 77` puis `telecharger_openmeteo` (T15, T16) | ✅ | 507 communes → 89 points (aucune à plus de 7 km). **623 séries** (7 modèles × 89 points) en 29 min avec la clé API, 0 erreur |
| 1.6 | DRIAS | Créer le compte sur le portail DRIAS | ✅ | Compte créé par Ethan le 27/11/2026 |
| 1.7 | DRIAS | « Simulations DRIAS-2020 : données quotidiennes corrigées [format Netcdf] » → formulaire ; ALADIN63_CNRM-CM5 ; Historique 1990-2005, RCP4.5 et RCP8.5 2006-2100 ; rectangle N 49.25 / S 48.05 / O 2.30 / E 3.65 ; `tasminAdjust`, `tasmaxAdjust`, `tasAdjust`, `prtotAdjust` | ✅ | **Une seule requête de données quotidiennes par commande** : 3 commandes. Livraison en zip (13 Mo pour l'historique, 76 Mo par RCP), extraits dans `brut/drias/` (zip gardés dans `brut/drias/zip/`) |
| 1.8 | DRIAS | `importer_drias` (sans `--zone` : les fichiers sont déjà découpés) | ✅ | Format réel conforme à l'adaptateur, sans modification : grille (j, i) 12 × 17, lat/lon 2D, `K` et `kg.m-2.s-1`. RCP45 et RCP85 : **204 points** chacun, 1990-2100, calendrier standard, 0 jour écarté ; ~6 min par simulation |
| 1.9 | Toutes | `rattacher_communes --source <SOURCE> --dept 77` | ✅ | 507 communes du 77, aucune au-delà du seuil d'alerte : Open-Meteo 89 points (7 km), NEX 20 points (20 km), DRIAS 108 points (6 km) |
| 1.10 | NEX | Passage à la France (`--zone france`) | ✅ | **Décidé le 27/11/2026**, fait du 27/11 ~20:50 au 28/11 07:34 (UTC) : 5 modèles × 2 scénarios, 1990-2100, **2 059 points** chacune, code de sortie 0, aucune erreur. **~1 h par simulation** (~6 min par décennie), ~10 h 45 en tout. **22 Go de séries + 15 Go de brut** (`brut/nex/` effaçable). Rattachement 77 : 507 communes sur 20 points, aucune à plus de 20 km. Bilan : 26 767 lignes E3 par simulation, **0 incohérence, 100 % CALCULABLE** ; E3 toutes sources : 281 073 lignes, en 82 min. API vérifiée sur un point de Nice (`P_43.625_7.125`). Open-Meteo et DRIAS France : non lancés, à décider avec l'équipe |
| 1.11 | Open-Meteo | Passage à la France : `rattacher_communes --dept france --paralleles 8 --sortie /data/reference/OPEN_METEO/france`, puis `telecharger_openmeteo --reference …/france/point_grille.csv --sans-csv --paralleles 6`, puis `bilan --source OPEN_METEO --paralleles 12` | ✅ | **Décidé le 28/11/2026.** Rattachement fait en 3 min : **34 746 communes → 6 399 points**, 450 communes à plus de 7 km (relief, littoral). Téléchargement du 28/11 11:09 au 18:45 UTC : **44 793 séries** (7 modèles × 6 399 points), 0 erreur, **7 h 36** (~1,6 série/s), **11 Go de séries** + 34 Go de cache effaçable (`cache/openmeteo`). Bilan `--paralleles 12` : **27 min** pour 577 941 lignes E3 ; tout CALCULABLE sauf EC_Earth3P_HR (2041-2050 AVEC_RESERVE, 2046-2050 NON_EVALUABLE : fin de série au 2050-01-01, comme sur le 77). Incohérences (arrondi au dixième de l'API, et FGOALS_f3_H : correction de biais variable par variable) : mêmes causes que sur le 77 (plan 2.4). Le rattachement du 77 (`reference/OPEN_METEO/`) reste celui de la comparaison des sources. **Corrigé le 30/11/2026** : le 28/11, seuls 6 351 des 6 399 points avaient une série (44 457 fichiers, dont 6 identifiants hors référence ; 54 points manquants, 159 communes), et 47 des cellules reçues plusieurs fois portaient des valeurs différentes selon la demande. Reprise des 104 points concernés (399 appels réseau, 0 erreur, 728 séries vérifiées contre le cache), 6 identifiants hors référence retirés : **6 399 points × 7 modèles = 44 793 séries**. Bilan refait avec `--reference` : 582 309 lignes E3 Open-Meteo, aucun point manquant. Fichiers d'avant la reprise : `F:/flora-data/sauvegarde/openmeteo_20261130/` |
| 1.12 | NEX + DRIAS | **Tous les modèles, France seulement** (demande du 28/11/2026). NEX : les 29 autres modèles du catalogue NASA × SSP245 / SSP585 (GFDL-CM4_gr2 écarté : même modèle que GFDL-CM4 sur une autre grille), 3 conteneurs `flora-nex-tous-0..2`, `--points reference/NEX_GDDP/france/point_grille.csv`. DRIAS : nouvelles commandes France entière sur le portail, une par simulation | ✅ | **France seulement** : la découpe NEX est un rectangle ; seuls **1 136 points sur 2 059** servent une commune (rattachement des 34 746 communes, aucune à plus de 20 km). Les 923 autres (pays voisins, mer) ne sont plus écrits, et ont été retirés des 10 premières simulations (`restreindre_points`) : séries NEX 22 → 12 Go, brut conservé. **NEX terminé le 29/11/2026** : **59 simulations** (30 modèles × 2 scénarios, moins HadGEM3-GC31-MM SSP245 que la NASA ne publie pas : son dossier ne garde que la partie historique, marquée NON_EVALUABLE au bilan), **1 136 points** chacune, 68 160 séries, **71 Go** (brut 87 Go). Environ 33 h au total : coupures du serveur NASA (injoignable, 502/504, SSL) sur 12 simulations, toutes rattrapées par relance (le brut déjà reçu est réutilisé). Calendrier 360 jours (HadGEM3, KACE, UKESM) : `temporal=all`, jours hors calendrier réel écartés. Bilan `--paralleles 12` : 76 min, **14 768 lignes par simulation, 100 % CALCULABLE**, 0 incohérence sauf INM-CM5-0 SSP245 (795 jours signalés, voir plan 2). **Modèles sans données utilisables chez la NASA** (vérifié dans le catalogue le 28/11/2026, écartés par l'import) : CESM2 et CESM2-WACCM (ni `tasmin` ni `tasmax` publiés), CMCC-CM2-SR5 (dossier `tasmin` historique vide), IITM-ESM (ni `tasmin` ni `tasmax`). Reste **30 modèles sur 34**. DRIAS : **limité à la référence ALADIN63_CNRM-CM5** (décidé le 28/11 : NEX et Open-Meteo suffisent ; le portail impose une commande manuelle par ligne, et a refusé les RCP entiers, « serveur hors service »). **Fait le 29/11/2026** : Historique 1990-2005 (commande 36440) + RCP4.5 et RCP8.5 commandés en 2006-2050 et 2050-2100 (36448, 36450, 36451, 36452 ; l'année 2050 en double est écartée). Import `--bloc-annees 15` : **4 h**, **9 872 points** par scénario, **25 Go**. Rattachement : **34 746 communes → 8 495 points**, 4 à plus de 6 km (Ouessant, Île-de-Sein, Le Conquet, Granville). Bilan : 128 336 lignes par scénario, **0 incohérence, 100 % CALCULABLE**. Deux défauts du vrai export France corrigés : lat/lon NaN hors France (contrôle de grille) et ~20 mailles côtières avec valeurs mais sans coordonnées (écartées, comptées dans les métadonnées). Les anciens RCP du 77 sont gardés dans `brut/drias/ancien_77/`. Script Tampermonkey `outils/drias_commandes.user.js` : remplit la page de commande (période, points France, 4 paramètres) |

### Mesures (27/11/2026)

| Source | Mesure | Valeur |
|---|---|---|
| NEX | Durée d'une simulation 1990-2100 sur le 77, 6 requêtes en parallèle | ~20 min (contre ~22 s par fichier, soit plus d'1 h, en séquentiel) |
| NEX | Série Parquet d'un point, 1990-2100 | 0,56 Mo |
| NEX | France, une simulation 1990-2100 (estimée d'après 2050) | brut ~1,8 Go + séries ~1,2 Go ; ~4 à 5 h de téléchargement |
| NEX | France, 5 modèles × 2 scénarios | **mesuré : 37 Go** (22 Go de séries + 15 Go de brut effaçable) ; **~10 h 45** de téléchargement, puis ~8 min de bilan par simulation |
| NEX | France, les 34 modèles × 2 scénarios | ~200 Go avec le brut, ~80 Go de séries seules |
| Open-Meteo | Sans clé | 1 série de 60 ans par minute, puis limite horaire après ~10 séries : **plusieurs semaines** pour le 77 |
| Open-Meteo | Avec clé | 623 séries en 29 min ; 148 Mo de séries et 483 Mo de cache pour le 77 |

**Décision pour 1.10 (prise le 27/11/2026)** : passer NEX à la France pour les 5 modèles × 2 scénarios déjà validés sur le 77
(estimé ~30 Go et ~2 jours ; mesuré 37 Go et ~10 h 45 sur `F:`), puis effacer `brut/nex/` si la place manque. Les 34 modèles ne sont utiles
que si l'équipe veut une synthèse sur un grand ensemble. Open-Meteo : France possible avec la clé, mais le
nombre de points (plusieurs milliers) est à mesurer avec `rattacher_communes` par département.
```
docker compose run --rm outils python -m flora_data.outils.telecharger_nex --modeles MRI-ESM2-0 CNRM-CM6-1 IPSL-CM6A-LR EC-Earth3 MPI-ESM1-2-HR --scenarios ssp245 ssp585 --debut 1990 --fin 2100 --zone france --paralleles 6
```

### Défauts trouvés sur les vraies données, et corrigés

| Défaut | Effet | Correction |
|---|---|---|
| NetcdfSubset : si la borne ouest est sous 0,125°, le serveur ajoute la maille 359,875 et **fabrique les longitudes** à partir de la borne (360,0 ; 360,25…) | Tout l'est de la France décalé de 0,125° (~9 km), sans aucune erreur | Le morceau est commence à 0,125 ; toute découpe hors de la grille est refusée avant d'entrer dans le cache (`sur_la_grille`) |
| Fichiers NEX en grille `gr` (CNRM-CM6-1, IPSL-CM6A-LR, EC-Earth3) | Modèles ignorés (« pas de fichier tasmin 1990 ») | L'expression des noms accepte `gn` et `gr` |
| `Stockage.simulations()` triait des objets non ordonnables | `/sante`, `/simulations` et `bilan` en erreur 500 dès 2 simulations | `Simulation` ordonnable |
| Le serveur NASA répond souvent 504 ou coupe la connexion | Simulation entière abandonnée | Reprise automatique, attente doublée à chaque essai (6 essais) |
| Open-Meteo : une série pèse plus que la limite par minute | Lot arrêté au 2e appel | Attente d'une minute sur la limite par minute ; arrêt (et motif dans le log) sur la limite horaire ou journalière ; parcours modèle par modèle |
| NEX : découpe demandée du 1er janvier au **31 décembre** | Modèles en calendrier de 360 jours (HadGEM3-GC31-LL et -MM, UKESM1-0-LL, KACE-1-0-G) refusés : HTTP 400 « dayOfMonth must be in the range [1,30] » | Chaque fichier NEX étant une année, la découpe prend toute sa période (`temporal=all`). Les 29 et 30 février du calendrier 360 jours sont écartés et comptés à l'import (18 jours par décennie) |
| DRIAS France : lat/lon `NaN` hors France, et ~20 mailles côtières avec valeurs sans coordonnées | Import refusé (« grille différente », NaN ≠ NaN), puis toutes les communes rattachées à un faux point `P_nan_nan` | Comparaison de grille tolérant les NaN ; mailles sans coordonnées écartées à l'import ; points sans coordonnées ignorés au rattachement |
| Open-Meteo : redemander les coordonnées d'un point renvoie parfois un autre point (57 des 6 399) ; la série était rangée sous le point reçu | 54 points sans série, des séries écrasées par une demande voisine, sans erreur ni alerte au bilan | Une réponse d'un autre point est refusée ; repli sur le centre d'une commune rattachée ; `bilan --reference` signale les points sans série |
| Image Docker sans la bibliothèque `libexpat1` (30/11/2026) | `rasterio` ne s'importait pas : export de la réserve utile impossible dans le conteneur | Paquet ajouté au `Dockerfile` |
| NEX : lectures NetCDF simultanées par les téléchargements parallèles (30/11/2026, vu aux tests dans l'image) | Arrêt du processus sur erreur de segmentation, possible avec `--paralleles` ; aucun relevé dans les journaux des imports passés | Verrou `VERROU_NETCDF` autour des lectures ; 97 tests, 5 passes dans l'image |
| Contrôle de cohérence jour par jour en Python | Bilan d'une simulation France : ~42 min (~7 h pour les 10) | Repérage vectoriel des jours suspects, puis description de ces seuls jours ; résultat identique (vérifié sur 351 bilans, 530 incohérences) |
| API : altitude inconnue (NEX) envoyée en `NaN` dans `/points?format=json` | JSON invalide pour un client strict (JavaScript `JSON.parse`) | Valeur manquante envoyée en `null` dans toutes les réponses JSON |
| Docker Desktop lancé depuis un service Windows (session 0) | `error getting credentials` au build | Lancer Docker Desktop depuis la session de l'utilisateur ; l'image de base est publique |

Points de vigilance :
- **Volume** : mesuré ci-dessus ; l'estimation de départ (~120 Go pour NEX) valait pour les 34 modèles. DRIAS (~200 Go France) reste à mesurer.
- **Reprise** : NEX garde ses découpes dans `brut/nex/` et Open-Meteo son cache. Une interruption ne coûte que le fichier en cours.
- **Clé Open-Meteo** : dans `.env` seulement ; elle n'apparaît ni dans les logs, ni dans le cache, ni dans les exports (vérifié).
- **R8** : une simulation = source × modèle × scénario. On ne les mélange jamais, ni dans les séries ni dans les synthèses.

## Plan 2 — Contrôle qualité des données

Objectif : savoir, pour chaque point × simulation × période, si la série est exploitable, sans jamais corriger une valeur.

| Étape | Action | État | Critère de fin |
|---|---|---|---|
| 2.1 | Bilan E3 commun (`qualite.py`), outil `bilan`, `GET /bilans` | ✅ | 56 tests passent (27/11/2026) |
| 2.2 | `python -m flora_data.outils.bilan` après chaque import | ✅ | Fait le 27/11/2026 pour les 3 sources (19 simulations) : `export/bilan_completude.csv`, 17 303 lignes. NEX et DRIAS : tout CALCULABLE, 0 incohérence |
| 2.3 | Lire le résumé de chaque simulation : CALCULABLE ≥ 93 %, AVEC_RESERVE ≥ 86 % | ✅ | Seule exception : **Open-Meteo EC_Earth3P_HR**, dont la série s'arrête au 2050-01-01 (T14). 2041-2050 → AVEC_RESERVE (90,5 %) et 2046-2050 → NON_EVALUABLE (81,9 %) sur ses 89 points. Tout le reste est CALCULABLE à 100 % |
| 2.4 | Examiner chaque incohérence (unités, `t_moy` hors bornes…) | ✅ | Voir « Anomalies expliquées » ci-dessous. Aucune erreur d'unité (aucune valeur hors [-60 ; 60] °C ni > 500 mm) |
| 2.5 | Comparer les sources sur 1991-2020, au même point : `python -m flora_data.outils.comparer_sources` | ✅ | `export/comparaison_sources_1991_2020.csv` ; tableau ci-dessous. **NEX EC-Earth3 signalé à DATA** |
| 2.6 | Charger E3 en base, ou au moins le transmettre à DATA, pour le badge de fiabilité (story 1.5) | ✅ | **`docs/transmission-data.md`** (28/11/2026) : livrables E3, couverture, écarts 1991-2020 par modèle, et 3 décisions demandées à DATA. **Réponses notées** (`points-ouverts.md` de l'application) : D1 FGOALS_f3_H gardé, jours incohérents traités comme manquants ; D2 une simulation sous 93 % sur un horizon ne vote pas (`NON_EVALUABLE`) ; D3 NEX EC-Earth3 gardé, comparaisons au sein d'une même source (R8) |

### Anomalies expliquées (2.4, 27/11/2026)

| Source / modèle | Jours touchés | Écart | Explication | Décision |
|---|---|---|---|---|
| DRIAS ALADIN63 | 11 jours en tout | 0,00 °C | Bruit de stockage float32 après K → °C : `t_moy` dépasse `t_max` de 1e-5 °C | Tolérance de 0,01 °C dans `qualite.py` : plus compté comme incohérence (valeurs inchangées) |
| Open-Meteo EC_Earth3P_HR, MRI, NICAM, CMCC | 1 à 237 jours (≤ 0,012 %) | 0,1 à 0,4 °C | Valeurs arrondies au dixième par l'API, chaque variable agrégée séparément | Signalé, sans effet sur le calcul |
| Open-Meteo **FGOALS_f3_H** | 3 688 jours (0,19 %), surtout mai à juillet ; 588 jours `t_min > t_max` | médiane 0,3 °C, p95 1,1 °C, max 1,9 °C | Correction de biais appliquée à chaque variable séparément (déjà vu au J1) | **À trancher par DATA** : garder FGOALS (0,19 % des jours) ou l'écarter des synthèses |
| NEX-GDDP (10 simulations) | 0 | — | — | — |

### Incohérences Open-Meteo sur la France (mesure du 30/11/2026, à expliquer)

Le tableau ci-dessus vaut pour le 77. Sur la France, les taux sont plus élevés et très inégaux selon le point
(jours incohérents sur 1991-2020 et 2021-2050) :

| Modèle | Taux moyen | Pire point | Points au-dessus de 1 % (sur 6 399) |
|---|---|---|---|
| FGOALS_f3_H | 0,905 % | 26,8 % | 2 147 |
| EC_Earth3P_HR | 0,239 % | 21,0 % | 294 |
| MRI_AGCM3_2_S | 0,211 % | 30,2 % | 265 |
| CMCC_CM2_VHR4 | 0,203 % | 18,7 % | 192 |
| MPI_ESM1_2_XR | 0,094 % | 20,2 % | 145 |
| NICAM16_8S | 0,058 % | 14,7 % | 80 |
| HiRAM_SIT_HR | 0,016 % | 10,8 % | 19 |

Mesure sur les séries entières (1990-2050) : écart médian de 0,2 à 0,5 °C selon le modèle, 95 % des écarts sous
0,8 à 1,9 °C, maximum 6,1 °C (`P_41.50_9.00`, MRI_AGCM3_2_S, 04/05/1992 : min 14,8, moyenne 11,5, max 8,7).
Les 5 pires points, tous modèles confondus, sont à Monacia-d'Aullène, Audierne, Figari, Granville et
Plonéour-Lanvern (8,9 à 11,8 % des jours). Le taux moyen varie peu avec l'altitude du point (0,23 à 0,31 %).
Cause non établie sur la France. La règle prévue (note §6) remplace `t_moy` par `(t_min + t_max) / 2` : elle ne
traite pas les jours où `t_min > t_max`. La note à DATA, fondée sur le 77, ne dit rien de tout cela.
`CALCULABLE` mesure la présence des jours, pas leur cohérence.

### Écarts entre sources, 1991-2020 (2.5)

Moyenne sur les 507 communes du 77, chaque commune au point de sa source ; référence DRIAS
(corrigé sur les observations SAFRAN). Une simulation par modèle (SSP245, RCP45, HIGHRESMIP).

| Source | t_min | t_max | t_moy | Précip. (mm/an) | Écart t_moy | Écart précip. |
|---|---|---|---|---|---|---|
| DRIAS CNRM-CM5 / ALADIN63 | 7,73 | 14,95 | 11,32 | 702 | 0 | 0 |
| Open-Meteo (7 modèles) | 7,48 | 15,06 | 11,30 | 722 | -0,02 °C | +20 mm (+3 %) |
| NEX-GDDP (5 modèles) | 7,94 | 16,06 | 12,00 | 644 | **+0,68 °C** | **-58 mm (-8 %)** |
| dont NEX EC-Earth3 | 8,63 | 16,69 | 12,66 | 652 | **+1,34 °C** | -50 mm |

Lecture : Open-Meteo et DRIAS sont très proches. NEX-GDDP est plus chaud en journée (t_max +1,1 °C)
et plus sec. Sa correction de biais repose sur une observation mondiale à 0,25°, moins fine que SAFRAN.
**EC-Earth3 (NEX) dépasse 1 °C d'écart** : à signaler à DATA (2.6). DRIAS n'est ici qu'un seul modèle :
la référence elle-même a son incertitude. Pour les indicateurs en degrés-jours, l'écart NEX se traduit
par des stades atteints plus tôt : ne comparer des résultats qu'au sein d'une même source (R8).

## Plan 3 — Base de données et rattachement

| Étape | Action | État | Critère de fin |
|---|---|---|---|
| 3.1 | Schéma multi-source : `rattachement_commune`, point par source, vues et requêtes | ✅ | Tests SQL et 10 tests de requêtes passent (`feature/j2-schema-sql`) |
| 3.2 | Fusionner dans `dev`, dans cet ordre : `j2-conception` → `j2-schema-sql` → `docker` → `chore/retrait-client-openmeteo` | ✅ | Fait le 04/12/2026 (décision D20), avec `j2-import-e2`, `j2-pages` et `j2-comptes`, poussé sur Forgejo. Seule `feature/j2-backlog` reste hors de `dev` |
| 3.3 | Script d'import E2 → `dim_point_grille`, `dim_commune`, `rattachement_commune` | ✅ | `scripts/importer_e2.py` (branche `feature/j2-import-e2`, poussée sur Forgejo et fusionnée dans `dev` le 04/12). Testé le 28/11/2026 sur PostgreSQL 16 avec les vrais E2 : **507 communes du 77 rattachées pour chacune des 3 sources** (89 points Open-Meteo, 20 NEX, 108 DRIAS), import rejoué sans doublon. 8 tests (`tests/test_import_e2.py`) + les 10 de `test_requetes_sql.py` passent |
| 3.4 | Ajouter les simulations NEX et DRIAS dans `dim_modele` (`source_donnees`, `code_api`, `scenario`) | ✅ | `sql/03_modeles_nex_drias.sql` : 10 NEX + 2 DRIAS, `retenu = false` en attente de DATA. À monter aussi dans `docker-entrypoint-initdb.d` lors de la fusion de `feature/docker` (3.2) |
| 3.5 | Prévenir DATA des changements du contrat (E2 par source, `id_point` à 3 décimales, `modele` en VARCHAR(60)) | ✅ / 🟡 | Contrat figé et tagué `contrat-v1` (T01, décision A4 du 04/12). La **v1.1** (agrégat `satisfaction_eau`, `sens = min_requis`) est proposée au §6 du contrat, pas encore validée ni taguée |

## Plan 4 — Moteur phénologique et précalcul

Objectif : stories 4.1 à 4.5 et T.1. Le moteur est un paquet Python pur qui lit des séries E1 et produit les faits.

| Étape | Action | Pôle | État |
|---|---|---|---|
| 4.1 | Référentiel blé tendre d'hiver, maïs grain et tournesol, sourcé et relu (T10, T11) | DATA | ✅ candidat : 16 règles relues par Lord (03-04/12, `verifie_par`), toutes `est_test = true` ; blé resourcé sans AgriClim (`0d639c8`) |
| 4.2 | Jeu de tests du moteur, résultats attendus écrits avant le code (T20) | DATA | ✅ `flora_data/tests/jeu_test_moteur/` (`ffbb06a`) |
| 4.3 | Moteur : cumul des degrés-jours, passage des stades, règles par stade, niveaux gradués (noteConception §3 à §5) | DATA (+DEV) | ✅ `flora_data/moteur.py`, vectorisé, identique à l'oracle T20 (`c2c0a08`) ; A7 corrigé (`41e2d72`) |
| 4.4 | Score, fenêtre de semis, verdict, synthèse entre modèles (4.3, 4.4) | DATA | ✅ vote par horizon (D2), verdict par commune dans `mv_verdict_commune` |
| 4.5 | Gestion des données manquantes avec les seuils 93 % / 86 % (noteConception §6), en s'appuyant sur E3 | DATA | ✅ conventions A7, A8, A11 testées |
| 4.6 | `precalcul.py` : séries → moteur → faits (CSV à clés naturelles) → `sql/20_charger_faits.sql` | DEV | ✅ France le 04/12 : 14 min, 0 erreur ; chargement ~30 min, base 3,9 Go, `fact_stade` 17,5 M lignes |
| 4.7 | Brancher le moteur sur `/evaluation` et `/cycle` de FLORA-Data (stories 1.7 et 4.6, après MVP) | DEV | 🔴 après MVP |
| 4.8 | Bilan hydrique FAO-56 et agrégat `satisfaction_eau` (règle d'eau du tournesol) | DATA | ✅ `flora_data/bilan_hydrique.py` (`32fee71`) ; pas de seuil d'eau trouvé pour le blé et le maïs |

Décision prise (C4, D16) : le moteur et le précalcul vivent dans **`sae301-flora-data`** ; l'application ne lit que les faits en base.

## Plan 5 — Application web (MVP)

Ordre du backlog : fiche culture → carte → détail.

| Étape | Story | Action | État |
|---|---|---|---|
| 5.1 | — | PostgreSQL en développement (`DATABASE_URL`) ; SQLAlchemy et psycopg dans `requirements.txt` | ✅ |
| 5.2 | 2.1, 2.2 | Fiche culture (requête `fiche_culture`) : stades, règles, sources, lignes de test signalées | ✅ |
| 5.3 | 1.1, 1.2 | Choix culture × période ; carte du département (toute la France) | ✅ carte du Gers en 0,5 s |
| 5.4 | 1.3, 1.5, T.1 | Détail commune : verdict, accord entre modèles, fourchette, fenêtre de semis, stade bloquant, badge de fiabilité | ✅ couches 1 et 2, réserve utile inconnue et distance au point signalées (C7) |
| 5.5 | 3.4 | Comparaison à la référence (`evolution_reference`) | ✅ requête `evolution_reference` sur la fiche commune |
| 5.6 | 6.7 | Choix de la source (Open-Meteo / NEX / DRIAS) et du scénario dans l'interface | 🔴 après MVP (D5 : Open-Meteo seul au MVP) |
| 5.7 | — | Comptes et favoris selon `rgpd.md` (D19, E4) | ✅ fusionné dans `dev` (`696aaf1`) ; envoi d'e-mail non branché |

Les pages lisent les faits réels de la base France (D18 : accueil, département, commune, culture, sources).

## Plan 6 — Conteneurs et hébergement

| Étape | Action | État |
|---|---|---|
| 6.1 | `docker compose up` des deux dépôts sur l'A16 (db + web d'un côté, flora-data de l'autre) | 🔴 |
| 6.2 | Vérifier que l'application joint FLORA-Data sur `FLORA_DATA_URL` (`host.docker.internal:8200`) | 🔴 |
| 6.3 | **Décision d'équipe** sur l'hébergement : serveur de l'IUT, VM, ou PC de l'équipe pendant les démos. L'offre gratuite d'AlwaysData ne peut porter que l'application et les faits précalculés | ✅ décision E1, **rectifiée le 10/12** : application et base (précalcul, seuils) sur AlwaysData ; seule l'API FLORA-Data reste en local |
| 6.4 | Selon la décision : déploiement de l'application (T17) ; FLORA-Data reste local si besoin | 🔴 reporté (E1) |

## Plan 7 — Organisation du code entre les PC et l'équipe

| Dépôt | Remote | Rôle |
|---|---|---|
| `sae301-flora-data` | `forgejo` (privé, mini-pc) | Pipeline data : synchronisé entre l'A16 et le PC fixe |
| `sae301-climat-cultures` | `origin` (GitHub, équipe) + `forgejo` (privé) | Application. Les branches J2 en cours passent par Forgejo tant qu'elles ne sont pas sur GitHub |

Routine sur chaque PC : `git pull` en arrivant, `git push` avant de partir.

| Étape | Action | État |
|---|---|---|
| 7.1 | Dépôt data sur Forgejo, relié sur l'A16 et le PC fixe | ✅ |
| 7.2 | Branches de l'application sur Forgejo, pour le PC fixe | voir le message de suivi |
| 7.3 | Pousser les branches J2 sur GitHub et ouvrir les PR vers `dev` (ordre du plan 3.2) quand l'équipe est prête | 🔴 seulement sur demande (D20) ; GitHub resté au 20/11 |
| 7.5 | Fusionner `feat/pipeline-donnees-reelles` dans `main` (dépôt data) | ✅ le 09/12 (`00817b9`, poussé sur Forgejo) |
| 7.4 | Ne jamais mettre de données (`data/`, `*.parquet`, `*.nc`) ni de `.env` dans Git (déjà dans `.gitignore`) | ✅ |

---

## Décisions et dépendances en attente

| Sujet | Qui | Bloque |
|---|---|---|
| ~~Compte DRIAS~~ | Ethan | Fait le 27/11/2026 |
| ~~Hébergement~~ | Équipe | E1 rectifiée le 10/12 : AlwaysData (application, base : précalcul et seuils) ; seule l'API FLORA-Data en local |
| ~~Emplacement du moteur~~ | Équipe | Décidé (C4 : `sae301-flora-data`) |
| ~~Validation du contrat~~ / v1.1 | DEV + DATA | `contrat-v1` figé (A4) ; v1.1 (`satisfaction_eau`) à valider |
| ~~Référentiel blé / maïs~~ | DATA | Candidat relu (16 règles, `est_test`) ; seuils d'eau du blé et du maïs introuvables |
| ~~Réponses de DATA (transmission 2.6)~~ | DATA | Reçues : D1, D2, D3 |
| Push des branches J2 sur GitHub | Ethan / équipe | Plan 7.3, sur demande |
