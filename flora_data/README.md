# FLORA-Data

Service local de séries climatiques : les adaptateurs importent chaque source dans un stockage
Parquet commun, au format E1 du contrat ; l'API les sert. Conception : `docs/conception/architecture.md` §3.4.

## Démarrer (PC de développement ou serveur, avec Docker)

1. Dans `.env` (jamais commité) :
   ```
   POSTGRES_PASSWORD=...
   SECRET_KEY=...
   FLORA_DATA_HOTE=D:/flora-data     # dossier des séries, sur un disque avec de la place (jusqu'à ~300 Go pour la France)
   ```
2. `docker compose up -d --build` lance la base, l'application (http://127.0.0.1:8100) et l'API (http://127.0.0.1:8200/sante).

## Importer NEX-GDDP-CMIP6

Premier essai, petit : un modèle, un scénario, deux ans, la Seine-et-Marne.
```
docker compose run --rm outils python -m flora_data.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77
```
Puis, une fois le volume et la durée mesurés : `--zone france --debut 1990 --fin 2100`, plusieurs modèles et les deux scénarios.
Reprenable : les découpes déjà téléchargées restent dans `brut/nex/`.

## API

| Requête | Réponse |
|---|---|
| `GET /sante` | état et nombre de simulations |
| `GET /simulations` | source × modèle × scénario disponibles |
| `GET /points?source=NEX_GDDP` | points de grille de la source |
| `GET /series?source=NEX_GDDP&modele=MRI-ESM2-0&scenario=SSP245&id_point=P_48.625_2.625&debut=2041-01-01&fin=2050-12-31` | série au format E1 (CSV ; `&format=json` pour du JSON) |
| `GET /evaluation`, `GET /cycle` | 501 tant que le moteur phénologique n'est pas intégré |

Paramètres validés contre le catalogue réel, limite de débit par adresse IP (`FLORA_DATA_DEBIT`, 120/min par défaut), lecture seule.

## Tests

`pytest flora_data/tests` : sans réseau, le serveur de la NASA est simulé.

## À vérifier au premier vrai téléchargement

- La découpe en deux morceaux de longitude (grille de 0 à 360°) est bien acceptée par le service NetcdfSubset.
- Le volume et la durée pour un modèle sur la France, avant de lancer les 34.
