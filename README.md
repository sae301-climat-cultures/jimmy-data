# FLORA-Data

Extraction des séries climatiques et API locale de FLORA2050. Chaque source a son adaptateur, qui
importe les données dans un stockage Parquet commun au format E1 du contrat. L'API sert ensuite ces séries.

**Dépôt séparé de l'application web** (`sae301-climat-cultures`, sur GitHub) et **local uniquement**.
Les deux dépôts ne communiquent que par le **contrat d'interface**
(`sae301-climat-cultures/docs/conception/contratInterface.md`, formats E1 à E3) et par l'API ci-dessous.
Si un format change, on modifie d'abord le contrat, puis les deux dépôts.
Conception du service : `architecture.md` §3.4 et `noteConception.md` §8, dans le dépôt de l'application.

## Contenu

| Chemin | Rôle |
|---|---|
| `flora_data/stockage.py` | Stockage Parquet, un fichier par point × simulation, au format E1 |
| `flora_data/adaptateurs/nex_gddp.py` | NEX-GDDP-CMIP6 : découpe France via THREDDS, conversion des unités, calendriers |
| `flora_data/adaptateurs/openmeteo_client.py` | Client Open-Meteo : cache, nouveaux essais, quota |
| `flora_data/export_series.py` | Export CSV E1 et bilan de complétude E3 |
| `flora_data/outils/` | Lignes de commande Open-Meteo : couverture, rattachement des communes, téléchargement |
| `flora_data/telecharger_nex.py` | Ligne de commande NEX-GDDP |
| `flora_data/api.py` | API locale |

## Démarrer (PC de développement ou serveur, avec Docker)

1. Copier `.env.example` en `.env`, puis régler `FLORA_DATA_HOTE` sur un disque avec de la place,
   par exemple `D:/flora-data`. Il faut jusqu'à ~300 Go pour la France.
2. `docker compose up -d --build` lance l'API sur http://127.0.0.1:8200/sante.

Toutes les données vont dans `FLORA_DATA_HOTE` (`/data` dans les conteneurs) :

```
series/<source>/<scenario>/<modele>/<id_point>.parquet   séries normalisées (E1), lues par l'API
catalogue/points_<source>.parquet                         points de grille de chaque source
brut/nex/                 découpes NetCDF téléchargées (reprise après arrêt)
cache/openmeteo/          réponses Open-Meteo en cache
reference/                point_grille.csv, commune_point.csv (E2)
export/openmeteo/         exports CSV Open-Meteo et bilan_completude.csv (E3)
```

## Importer NEX-GDDP-CMIP6

Premier essai, volontairement petit : un modèle, un scénario, deux ans, la Seine-et-Marne.
```
docker compose run --rm outils python -m flora_data.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77
```
Une fois le volume et la durée mesurés : `--zone france --debut 1990 --fin 2100`, avec plusieurs modèles et les deux scénarios.

## Importer Open-Meteo

```
docker compose run --rm outils python -m flora_data.outils.verifier_couverture
docker compose run --rm outils python -m flora_data.outils.rattacher_communes --dept 77
docker compose run --rm outils python -m flora_data.outils.telecharger_series
```

## API

| Requête | Réponse |
|---|---|
| `GET /sante` | État du service et nombre de simulations |
| `GET /simulations` | Combinaisons source × modèle × scénario disponibles |
| `GET /points?source=NEX_GDDP` | Points de grille de la source |
| `GET /series?source=NEX_GDDP&modele=MRI-ESM2-0&scenario=SSP245&id_point=P_48.625_2.625&debut=2041-01-01&fin=2050-12-31` | Série au format E1, en CSV (`&format=json` pour du JSON) |
| `GET /evaluation`, `GET /cycle` | 501 tant que le moteur phénologique n'est pas intégré |

Les paramètres sont vérifiés contre le catalogue réel. Le débit est limité par adresse IP
(`FLORA_DATA_DEBIT`, 120 requêtes/min par défaut). L'API est en lecture seule.

## Tests

`pytest` à la racine. Les tests tournent sans réseau : les serveurs de la NASA et d'Open-Meteo sont simulés.

## À vérifier au premier vrai téléchargement

- La découpe en deux morceaux de longitude (grille de 0 à 360°) est-elle bien acceptée par le service NetcdfSubset ?
- Le volume et la durée pour un modèle sur la France, avant de lancer les 34.

## Reste à faire

- Bilan de complétude E3 commun à toutes les sources. Aujourd'hui, seul Open-Meteo en produit un, NEX-GDDP non.
- Adaptateur DRIAS-2020, qui attend le compte sur le portail DRIAS.
- `/evaluation` et `/cycle`, qui attendent le moteur phénologique.
