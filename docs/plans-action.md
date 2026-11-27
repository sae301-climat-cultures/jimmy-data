# Plans d'action — FLORA2050 (SAÉ 3.01, FA2)

État au 27/11/2026. Les numéros T.. et les stories renvoient au backlog J2
(`sae301-climat-cultures`, branche `feature/j2-backlog`).
Légende : ✅ fait · 🟡 codé, pas encore validé sur des données réelles · 🔴 à faire · ⛔ bloqué.

## Vue d'ensemble

| # | Plan | Où | État | Ce qui bloque |
|---|---|---|---|---|
| 1 | Pipeline d'extraction (3 sources) | `sae301-flora-data` | 🟡 | Premiers téléchargements réels, compte DRIAS |
| 2 | Contrôle qualité des données | `sae301-flora-data` | 🟡 | Données réelles |
| 3 | Base de données et rattachement | `sae301-climat-cultures` / `feature/j2-schema-sql` | 🟡 | Fusion, chargement des E2 |
| 4 | Moteur phénologique et précalcul | à créer (`calcul/`) | 🔴 | Référentiel blé/maïs (DATA) |
| 5 | Application web | `sae301-climat-cultures` | 🔴 | Faits en base (plan 4) |
| 6 | Conteneurs et hébergement | les deux dépôts | 🟡 | Décision d'équipe |
| 7 | Organisation du code entre les PC et l'équipe | Forgejo / GitHub | ✅ / 🔴 | Push des branches J2 sur GitHub |

Chemin critique du MVP : **1 → 2 → 3 → 4 → 5**. Le plan 6 peut avancer en parallèle.

---

## Plan 1 — Pipeline d'extraction

Objectif : pour chaque source, des séries E1 du 77 (puis de la France) dans le stockage Parquet, servies par l'API.

| Étape | Source | Commande (conteneur `outils`) | État | Critère de fin |
|---|---|---|---|---|
| 1.1 | — | `docker compose up -d --build` sur l'A16 ou le PC fixe | 🔴 | `http://127.0.0.1:8200/sante` répond |
| 1.2 | NEX-GDDP | `python -m flora_data.outils.telecharger_nex --modeles MRI-ESM2-0 --scenarios ssp245 --debut 2049 --fin 2050 --zone 77` | 🔴 | Les 2 morceaux de longitude sont acceptés ; volume et durée notés ici |
| 1.3 | NEX-GDDP | Même commande, `--debut 1990 --fin 2100`, puis 3 à 5 modèles et les 2 scénarios | 🔴 | `/simulations` liste les modèles ; volume total estimé pour la France |
| 1.4 | Open-Meteo | `python -m flora_data.outils.verifier_couverture` (T14) | 🔴 | Dernière date servie par modèle ; `FIN_SERIE` ajustée |
| 1.5 | Open-Meteo | `rattacher_communes --source OPEN_METEO --dept 77` puis `telecharger_openmeteo` (T15, T16) | 🔴 | Séries des 7 modèles pour tous les points du 77 ; quota respecté |
| 1.6 | DRIAS | Créer le compte sur le portail DRIAS | ⛔ | Compte actif (à faire par Ethan) |
| 1.7 | DRIAS | Commander 1 couple GCM/RCM, RCP 4.5 et 8.5 + historique, NetCDF, variables `tasminAdjust`, `tasmaxAdjust`, `tasAdjust`, `prtotAdjust` | 🔴 | Fichiers déposés dans `brut/drias/` |
| 1.8 | DRIAS | `python -m flora_data.outils.importer_drias --zone 77` | 🟡 | Import sans erreur ; sinon, adapter `adaptateurs/drias.py` au vrai format |
| 1.9 | Toutes | `rattacher_communes --source NEX_GDDP` / `DRIAS --dept 77` | 🔴 | `reference/<SOURCE>/commune_point.csv` : moins de 1 % des communes au-delà du seuil d'alerte |
| 1.10 | Toutes | Passage à la France (`--zone france`) | 🔴 | Après 1.2 et 1.3 : décision prise d'après le volume mesuré |

Points de vigilance :
- **Volume** : environ 120 Go pour NEX et environ 200 Go pour DRIAS sur la France. `FLORA_DATA_HOTE` doit pointer vers un disque qui a la place.
- **Reprise** : NEX garde ses découpes dans `brut/nex/` et Open-Meteo son cache. Une interruption ne coûte que le fichier en cours.
- **R8** : une simulation = source × modèle × scénario. On ne les mélange jamais, ni dans les séries ni dans les synthèses.

## Plan 2 — Contrôle qualité des données

Objectif : savoir, pour chaque point × simulation × période, si la série est exploitable, sans jamais corriger une valeur.

| Étape | Action | État | Critère de fin |
|---|---|---|---|
| 2.1 | Bilan E3 commun (`qualite.py`), outil `bilan`, `GET /bilans` | ✅ | 44 tests passent |
| 2.2 | `python -m flora_data.outils.bilan` après chaque import | 🔴 | `export/bilan_completude.csv` produit pour toutes les sources |
| 2.3 | Lire le résumé de chaque simulation : CALCULABLE ≥ 93 %, AVEC_RESERVE ≥ 86 % | 🔴 | Liste des simulations ou points écartés, avec la raison |
| 2.4 | Examiner chaque incohérence : unités (température hors [-60 ; 60] °C), `t_moy` hors bornes (déjà vu sur FGOALS au J1) | 🔴 | Chaque type d'anomalie a une explication notée dans ce document |
| 2.5 | Comparer les sources sur la période de référence 1991-2020, au même point (écarts de moyenne par variable) | 🔴 | Tableau des écarts ; une source trop éloignée est signalée à DATA |
| 2.6 | Charger E3 en base, ou au moins le transmettre à DATA, pour le badge de fiabilité (story 1.5) | 🔴 | DATA décide de l'exploitabilité à partir de E3 (contrat §5) |

## Plan 3 — Base de données et rattachement

| Étape | Action | État | Critère de fin |
|---|---|---|---|
| 3.1 | Schéma multi-source : `rattachement_commune`, point par source, vues et requêtes | ✅ | Tests SQL et 10 tests de requêtes passent (`feature/j2-schema-sql`) |
| 3.2 | Fusionner dans `dev`, dans cet ordre : `j2-conception` → `j2-schema-sql` → `docker` → `chore/retrait-client-openmeteo` | 🔴 | `dev` contient le schéma, les conteneurs et la doc à jour |
| 3.3 | Script d'import E2 → `dim_point_grille`, `dim_commune`, `rattachement_commune` | 🔴 | Les communes du 77 sont rattachées pour chaque source importée |
| 3.4 | Ajouter les simulations NEX et DRIAS dans `dim_modele` (`source_donnees`, `code_api`, `scenario`) | 🔴 | Une ligne par simulation réellement importée |
| 3.5 | Prévenir DATA des changements du contrat (E2 par source, `id_point` à 3 décimales, `modele` en VARCHAR(60)) | 🔴 | Contrat relu et validé par les deux pôles (T01) |

## Plan 4 — Moteur phénologique et précalcul

Objectif : stories 4.1 à 4.5 et T.1. Le moteur est un paquet Python pur qui lit des séries E1 et produit les faits.

| Étape | Action | Pôle | État |
|---|---|---|---|
| 4.1 | Référentiel blé tendre d'hiver et maïs grain, sourcé et relu (T10, T11) | DATA | 🔴 |
| 4.2 | Jeu de tests du moteur, résultats attendus écrits avant le code (T20) | DATA | 🔴 |
| 4.3 | `calcul/` : cumul des degrés-jours, passage des stades, règles par stade, niveaux gradués (noteConception §3 à §5) | DATA (+DEV) | 🔴 |
| 4.4 | Score, fenêtre de semis, verdict, synthèse entre modèles (4.3, 4.4) | DATA | 🔴 |
| 4.5 | Gestion des données manquantes avec les seuils 93 % / 86 % (noteConception §6), en s'appuyant sur E3 | DATA | 🔴 |
| 4.6 | `precalcul.py` : séries (API FLORA-Data) → moteur → `fact_indicateur`, `fact_semis`, `fact_stade`, `completude` | DEV | 🔴 |
| 4.7 | Brancher le moteur sur `/evaluation` et `/cycle` de FLORA-Data (stories 1.7 et 4.6, après MVP) | DEV | 🔴 |

Décision à prendre : le moteur vit-il dans `sae301-flora-data` (à côté des séries) ou dans le dépôt de l'application ?
Recommandation : **dans `sae301-flora-data`**. Le précalcul et `/evaluation` en ont besoin. L'application, elle, ne lit que les faits en base.

## Plan 5 — Application web (MVP)

Ordre du backlog : fiche culture → carte → détail.

| Étape | Story | Action | État |
|---|---|---|---|
| 5.1 | — | PostgreSQL en développement (`DATABASE_URL`) ; ajouter SQLAlchemy et psycopg à `requirements.txt`, qui est aussi à réencoder en UTF-8 | 🔴 |
| 5.2 | 2.1, 2.2 | Fiche culture (requête `fiche_culture`) : stades, règles, sources, lignes de test signalées | 🔴 |
| 5.3 | 1.1, 1.2 | Choix culture × période ; carte Leaflet des communes du 77 (`carte_communes`) | 🔴 |
| 5.4 | 1.3, 1.5, T.1 | Détail commune : verdict, accord entre modèles, fourchette, fenêtre de semis, stade bloquant, badge de fiabilité | 🔴 |
| 5.5 | 3.4 | Comparaison à la référence (`evolution_reference`) | 🔴 |
| 5.6 | 6.7 | Choix de la source (Open-Meteo / NEX / DRIAS) et du scénario dans l'interface | 🔴 |

Tant que le moteur n'existe pas, l'application se développe sur des **faits d'exemple** au bon format (architecture §3.2).

## Plan 6 — Conteneurs et hébergement

| Étape | Action | État |
|---|---|---|
| 6.1 | `docker compose up` des deux dépôts sur l'A16 (db + web d'un côté, flora-data de l'autre) | 🔴 |
| 6.2 | Vérifier que l'application joint FLORA-Data sur `FLORA_DATA_URL` (`host.docker.internal:8200`) | 🔴 |
| 6.3 | **Décision d'équipe** sur l'hébergement : serveur de l'IUT, VM, ou PC de l'équipe pendant les démos. L'offre gratuite d'AlwaysData ne peut porter que l'application et les faits précalculés | ⛔ |
| 6.4 | Selon la décision : déploiement de l'application (T17) ; FLORA-Data reste local si besoin | 🔴 |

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
| 7.3 | Pousser les branches J2 sur GitHub et ouvrir les PR vers `dev` (ordre du plan 3.2) quand l'équipe est prête | 🔴 |
| 7.4 | Ne jamais mettre de données (`data/`, `*.parquet`, `*.nc`) ni de `.env` dans Git (déjà dans `.gitignore`) | ✅ |

---

## Décisions et dépendances en attente

| Sujet | Qui | Bloque |
|---|---|---|
| Compte DRIAS | Ethan | Plan 1 (1.6 à 1.8) |
| Hébergement | Équipe | Plan 6 |
| Emplacement du moteur | Équipe | Plan 4 |
| Validation du contrat modifié | DEV + DATA | Plans 3 et 4 |
| Référentiel blé / maïs | DATA | Plan 4 |
| Push des branches J2 sur GitHub | Ethan / équipe | Plan 7.3 |
