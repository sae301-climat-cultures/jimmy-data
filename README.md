# Jimmy-Data (ex-FLORA-Data)

Extraction des séries climatiques de FLORA2050, contrôle qualité et API locale. Chaque source a son
adaptateur, qui importe les données dans un stockage Parquet commun au format E1 du contrat.
Un contrôle qualité commun produit le bilan E3, et l'API sert les séries et les bilans.

**Dépôt séparé de l'application web** (`sae301-climat-cultures`). Dépôt GitHub : `sae301-climat-cultures/jimmy-data`.

**Nom.** L'API s'appelait FLORA-Data jusqu'au 16/12/2026. Tout est renommé : paquet Python `jimmy_data` (`python -m jimmy_data.…`), variables `JIMMY_DATA_*` (dans un ancien `.env`, renommer `FLORA_DATA_HOTE` en `JIMMY_DATA_HOTE`), dossier de données `jimmy-data`.
Les deux dépôts ne communiquent que par le **contrat d'interface**
(`sae301-climat-cultures/docs/conception/contratInterface.md`, formats E1 à E3) et par l'API ci-dessous.
Si un format change, on modifie d'abord le contrat, puis les deux dépôts.

## Sources

| Source | Accès | Adaptateur | État |
|---|---|---|---|
| Open-Meteo Climate | API HTTP, quota d'appels | `adaptateurs/open_meteo.py` et `openmeteo_client.py` | **France importée** (28-30/11) : 7 modèles × 6 399 points, 44 793 séries ; seule source retenue au MVP (D5) |
| NEX-GDDP-CMIP6 (NASA) | THREDDS, découpe France, sans compte | `adaptateurs/nex_gddp.py` | **France importée** (29/11) : 30 modèles, 59 simulations, 1 136 points |
| DRIAS-2020 (Météo-France) | Commande sur le portail, compte obligatoire | `adaptateurs/drias.py` | **France importée** (29/11) : ALADIN63_CNRM-CM5, RCP4.5 et RCP8.5, 9 872 points ; validé sur un vrai export |

Détail et chiffres : `docs/plans-action.md` (plan 1).

Règle R8 : une simulation = source × modèle × scénario. Elles ne sont jamais mélangées.

## Contenu

| Chemin | Rôle |
|---|---|
| `jimmy_data/stockage.py` | Stockage Parquet : séries, catalogue des points, métadonnées, bilans |
| `jimmy_data/qualite.py` | **Contrôle qualité commun** : bilan E3 de n'importe quelle série |
| `jimmy_data/periodes.py` | Périodes de lecture, copie de `dim_horizon` |
| `jimmy_data/rattachement.py` | Rattachement commune × source → point (E2) |
| `jimmy_data/export.py` | Écriture des CSV E1, E2 et E3 |
| `jimmy_data/adaptateurs/` | Une source → séries E1 dans le stockage |
| `jimmy_data/outils/` | Lignes de commande (import, rattachement, bilan) |
| `jimmy_data/api.py` | API locale |
| `docs/seuils-toutes-cultures/` | Tableau de tous les seuils de cultures relevés (J1 + J2), régénéré par `outils/fusion_seuils.py` |

## Démarrer (PC de développement ou serveur, avec Docker)

1. Copier `.env.example` en `.env`, puis régler `JIMMY_DATA_HOTE` sur un disque avec de la place,
   par exemple `D:/jimmy-data`. Il faut jusqu'à ~300 Go pour la France.
2. `docker compose up -d --build` lance l'API sur http://127.0.0.1:8200/sante.

Toutes les données vont dans `JIMMY_DATA_HOTE` (`/data` dans les conteneurs), jamais dans Git :

```
series/<source>/<scenario>/<modele>/<id_point>.parquet   séries normalisées (E1), lues par l'API
catalogue/points_<source>.parquet                         points de grille de chaque source
meta/<source>/<scenario>/<modele>.json                    calendrier du modèle, fichiers, jours écartés
bilans/<source>/<scenario>/<modele>.parquet               bilan de complétude (E3)
brut/nex/        découpes NetCDF NEX téléchargées (reprise après arrêt)
brut/drias/      fichiers NetCDF commandés sur le portail DRIAS (à déposer ici)
cache/openmeteo/ réponses Open-Meteo en cache
reference/<SOURCE>/   point_grille.csv, commune_point.csv (E2)
export/          bilan_completude.csv (E3, toutes sources) ; export/openmeteo/ : CSV E1 Open-Meteo
```

Dans les commandes ci-dessous, `outils` est le conteneur ponctuel : `docker compose run --rm outils python -m …`.

## Le pipeline, source par source

**NEX-GDDP-CMIP6.** Premier essai, volontairement petit : un modèle, un scénario, deux ans, la Seine-et-Marne.
```
python -m jimmy_data.outils.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77
```
Une fois le volume et la durée mesurés : `--zone france --debut 1990 --fin 2100`, avec plusieurs modèles et les deux scénarios.
`--paralleles N` (4 par défaut) règle le nombre de découpes téléchargées en même temps.

**DRIAS-2020.** Commander sur le portail les données quotidiennes corrigées (tasmin, tasmax, tas et prtot
en « Adjust »), en NetCDF, historique et RCP. Déposer les fichiers dans `brut/drias/`, puis :
```
python -m jimmy_data.outils.importer_drias --zone 77
```
Si le modèle ou le scénario n'est ni dans les attributs du fichier ni dans son nom : `--modele` et `--scenario`.

**Open-Meteo.**
```
python -m jimmy_data.outils.verifier_couverture
python -m jimmy_data.outils.rattacher_communes --source OPEN_METEO --dept 77
python -m jimmy_data.outils.telecharger_openmeteo
```
France entière (avec la clé API) : `rattacher_communes --dept france --paralleles 8 --sortie /data/reference/OPEN_METEO/france`,
puis `telecharger_openmeteo --reference /data/reference/OPEN_METEO/france/point_grille.csv --sans-csv --paralleles 6`
(6 399 points × 7 modèles, ~6 h 30, ~47 Go). `--sans-csv` : séries dans le stockage et l'API seulement.

**Ensuite, pour chaque source :**
```
python -m jimmy_data.outils.rattacher_communes --source NEX_GDDP --dept 77    (ou DRIAS)
python -m jimmy_data.outils.bilan --paralleles 12                            (toutes les simulations)
python -m jimmy_data.outils.comparer_sources                                  (écarts entre sources, 1991-2020)
python -m jimmy_data.outils.bilan --source OPEN_METEO --reference /data/reference/OPEN_METEO/france/point_grille.csv
                                                                              (signale les points sans série)
```

**Données de référence pour l'application** (après les imports et le rattachement France) :
```
python -m jimmy_data.outils.exporter_contours     reference/contours/communes_<dept>.geojson (ODbL, IGN Admin Express)
python -m jimmy_data.outils.exporter_catalogue    reference/modeles.csv (simulations : institut, résolution, dates)
python -m jimmy_data.outils.exporter_sols         reference/sol/ : réserve utile par commune et par point
python -m jimmy_data.outils.exporter_rendements   reference/rendements/ : rendements départementaux Agreste
python -m jimmy_data.outils.extraire_stics        reference/referentiel/ : seuils par phase des fichiers STICS dans
                                                  brut/modeles/ (blé : doi:10.57745/FDPIXY ; maïs, colza, tournesol :
                                                  dépôts SticsRPacks, voir docs/verification-referentiel-cultures.md)
python -m jimmy_data.outils.explorer_jours_toleres  jours de stress par stade sur le passé et lien avec les rendements
                                                  (exploration pour la calibration, après SAFRAN et rendements)
python -m jimmy_data.outils.preparer_referentiel    reference/referentiel/candidat/ : référentiel candidat au format des
                                                  tables (SQL), lignes de test, maïs et 9 règles relus
```

**Climat observé (calibration)**, dans un stockage séparé `observations/` :
```
python -m jimmy_data.outils.importer_safran --debut 1990 --fin 2025
JIMMY_DATA_DIR=/data/observations python -m jimmy_data.outils.bilan --paralleles 12
JIMMY_DATA_DIR=/data/observations python -m jimmy_data.outils.rattacher_communes --source SAFRAN --dept france
    --communes /data/reference/NEX_GDDP/france/commune_point.csv --sortie /data/reference/SAFRAN/france
```
Fichiers à placer au préalable dans `brut/` (aucun compte) :
- `safran/QUOT_SIM2_<année>.csv.gz` et `safran/doc/coordonnees_grille_safran_lambert-2-etendu.csv` :
  data.gouv.fr, jeu « Données changement climatique - SIM quotidienne » ;
- `sol/AWCr_mm_0_200.tif` et `AWCr_mm_0_200.sd.tif` : doi:10.15454/9IRARJ (Recherche Data Gouv) ;
- `agreste/` : le classeur départemental extrait de l'archive « SAA séries longues » d'agreste.agriculture.gouv.fr.

## Contrôle qualité (E3)

`qualite.bilan()` s'applique à toutes les sources, pour chaque point × simulation × période de `dim_horizon`
couverte au moins un an. Les valeurs ne sont **jamais corrigées** : elles sont comptées et décrites.

| Contrôle | Champs E3 |
|---|---|
| Jours attendus (bissextiles comprises), présents, doublons, hors plage | `n_attendues`, `n_presentes`, `n_doublons`, `n_hors_plage`, `t_dates` |
| Part des jours renseignés, variable par variable | `t_t_min`, `t_t_max`, `t_t_moy`, `t_precip` |
| Cohérence : `t_min > t_max`, `t_moy` hors `[t_min ; t_max]`, `precip < 0` | `n_incoherences`, `commentaire` |
| Vraisemblance : température hors [-60 ; 60] °C, precip > 500 mm/jour (erreur d'unité) | `n_incoherences`, `commentaire` |
| Calendrier du modèle (360 jours, sans 29 février) : jours absents par construction | `commentaire` |

Les seuils de lecture sont ceux de `param_calcul` : 93 % pour CALCULABLE et 86 % pour AVEC_RESERVE.
L'outil `bilan` affiche la répartition par simulation.

## API

| Requête | Réponse |
|---|---|
| `GET /sante` | État du service et nombre de simulations |
| `GET /simulations` | Combinaisons source × modèle × scénario disponibles |
| `GET /points?source=NEX_GDDP` | Points de grille de la source |
| `GET /series?source=NEX_GDDP&modele=MRI-ESM2-0&scenario=SSP245&id_point=P_48.625_2.625&debut=2041-01-01&fin=2050-12-31` | Série au format E1, en CSV (`&format=json` pour du JSON) |
| `GET /bilans?source=NEX_GDDP&modele=MRI-ESM2-0&scenario=SSP245[&id_point=…][&periode=2041-2050]` | Bilan E3, en CSV ou JSON |
| `GET /communes?source=OPEN_METEO&departement=77` | Rattachement commune → point (E2), en CSV ou JSON |
| `GET /v1/climate?latitude=48.54&longitude=2.66&start_date=2049-01-01&end_date=2049-12-31&models=MRI_AGCM3_2_S&daily=temperature_2m_min,precipitation_sum` | **Comme l'API Climate d'Open-Meteo**, mais servi depuis nos séries (voir plus bas) |
| `GET /faits` | Simulations précalculées : source, scénario, tables, modèles |
| `GET /faits/fact_indicateur?source=OPEN_METEO&scenario=HIGHRESMIP&departement=77[&culture=…][&modele=…][&horizon=2041-2050]` | Résultats précalculés d'une table (`fact_indicateur`, `fact_semis`, `fact_stade`, `fact_resume_climat`, `completude`), en CSV (en-tête `X-Lignes`) ou JSON. `departement` ou `id_point` est obligatoire |
| `GET /evaluation`, `GET /cycle` | 501 tant que le moteur phénologique n'est pas intégré |

Les paramètres sont vérifiés contre le catalogue réel. Le débit est limité par adresse IP
(`JIMMY_DATA_DEBIT`, 120 requêtes/min par défaut). L'API est en lecture seule.

**Clé d'accès.** Si `JIMMY_DATA_CLE` est définie, toutes les routes sauf `/sante` demandent la clé,
dans l'en-tête `X-Cle-API` (ou le paramètre `apikey`, comme chez Open-Meteo). Sans elle, l'API
reste ouverte : c'est le cas sur le poste, où elle n'écoute que 127.0.0.1.

### `/v1/climate` : un client Open-Meteo branché sur nos fichiers

Un client écrit pour `https://climate-api.open-meteo.com/v1/climate` marche en changeant seulement
l'adresse : mêmes paramètres, même réponse (`daily.time` et une liste par variable, suffixée par
le modèle quand plusieurs modèles sont demandés), mêmes erreurs (`{"error": true, "reason": …}`,
HTTP 400). Aucun appel ne part vers Open-Meteo, donc il n'y a aucun quota.

- Variables : `temperature_2m_min`, `temperature_2m_max`, `temperature_2m_mean`, `precipitation_sum`.
- Point : celui de notre grille le plus proche qui a une série (15 km au plus). La réponse ajoute
  `id_point`, `distance_km`, `source` et `scenario`.
- En plus d'Open-Meteo : `source` (`OPEN_METEO` par défaut, `DRIAS`, `NEX_GDDP`) et `scenario`
  (obligatoire pour DRIAS : `RCP45` ou `RCP85`).
- `timezone`, `cell_selection` et `disable_bias_correction` sont acceptés, sans effet.

### `/faits` : fichiers aujourd'hui, base demain

La route lit les CSV écrits par `precalcul.py` (`export/precalcul/<source>/<scenario>/<table>/<modele>.csv`)
et les rend tels quels. Quand les précalculs seront chargés en base (projet complet), il suffira de
régler `JIMMY_DATA_FAITS=base` et `JIMMY_DATA_FAITS_DSN` (PostgreSQL, schéma `JIMMY_DATA_FAITS_SCHEMA`,
`precalcul` par défaut) : une table par type de fait, avec les colonnes des CSV plus `source` et
`scenario`. La route et le client ne changent pas (`jimmy_data/faits.py`, test
`test_faits_en_base_rend_la_meme_chose_que_les_fichiers`).

## Tests

```
pip install -r requirements-dev.txt
pytest
```
Les tests tournent sans réseau : la NASA, Open-Meteo et les fichiers DRIAS sont simulés.

## Premiers téléchargements réels (27/11/2026)

Résultats, durées et volumes : `docs/plans-action.md`, plan 1. En bref :
- NEX : découpe en deux morceaux validée (le morceau est commence à 0,125°, sinon le serveur fabrique des
  longitudes fausses) ; ~20 min par simulation sur le 77 avec `--paralleles 6` ; France (5 modèles × 2 scénarios) : ~1 h et ~3,7 Go par simulation, 37 Go en tout dont 15 Go de brut effaçable.
- Open-Meteo : EC_Earth3P_HR s'arrête au 2050-01-01 ; sans clé, ~10 séries par heure, d'où la clé API.
- DRIAS : format réel validé sur CNRM-CM5 / ALADIN63, sans modification de l'adaptateur. Le portail n'accepte
  qu'une requête de données quotidiennes par commande : une commande par simulation.

## Reste à faire

- `/evaluation` et `/cycle`, qui attendent le moteur phénologique.
- DRIAS au format texte (CSV du portail), si le NetCDF n'est pas proposé pour certaines variables.
