# T20 : jeu de tests du moteur, avec résultats attendus

SAÉ 3.01 · FLORA2050 · groupe FA2 · J2 (pôle DATA). Réf. : `docs/conception/noteConception.md` §4 à §6, `contratInterface.md` §8.

**But.** Avant d'écrire le moteur (plan 4), fixer par des cas simples ce qu'il doit répondre. La feuille de route demande
de couvrir les cas limites : **année sans gel** (T01), **canicule** (T03, T04), **valeur manquante** (T05, T06).

```
pytest jimmy_data/tests/jeu_test_moteur -v          # 79 tests
python jimmy_data/tests/jeu_test_moteur/generer_series.py     # régénère series/*.csv
```

| Fichier | Rôle |
|---|---|
| `culture_test.json` | Culture **fictive** à 3 stades, 3 règles, `methode_dj` de la culture, paramètres de `param_calcul`. Pas du référentiel. |
| `culture_ble_test.json` | Culture fictive d'**automne** (T12) : 2 stades, `PLAFOND` à 10. Pas du référentiel. |
| `series/T01..T12.csv` | Séries au format E1 (contrat §3), point fictif : 2045-03-01 → 2045-06-30 (T12 : 2045-12-01 → 2046-02-28) |
| `generer_series.py` | Génère les séries (déterministe, aucun aléa) |
| `attendus.json` | Résultats attendus, **écrits à la main** depuis la spec |
| `oracle.py` | Calculateur de **référence** (pas le moteur) : applique la spec à la lettre, avec des fractions exactes |
| `test_jeu_moteur.py` | Compare l'oracle à `attendus.json`. Le jour où `flora.calcul` existe, on change l'import : séries et attendus restent. |

## La culture de test

`t_base = 0`, `methode_dj = SIMPLE`, `duree_max_cycle = 120`, semis le **2045-03-01**.

| Stade | `dj_passage` | Règle | Test du jour | Limite du stade | Éliminatoire |
|---|---|---|---|---|---|
| 1 Levée | 100 | `GEL` (FROID) | `t_min <= -2` | 3 jours max | non |
| 2 Floraison | 200 | `ECHAUDAGE` (CHALEUR) | `t_max > 25` | 4 jours max | **oui** |
| 3 Remplissage | 300 | `PLUIE` (EAU) | cumul de `precip` | 100 mm **min** | non |

Jour de base : `t_min 5 · t_max 15 · t_moy 10 · precip 4` : **10 degrés-jours par jour**. Sans événement :
Levée 10 jours (02-03 au 11-03), Floraison 20 jours (12-03 au 31-03), Remplissage 30 jours (01-04 au 30-04), **récolte le 2045-04-30**.

## Les cas, calculés à la main

| Cas | Série (écart au jour de base) | Calcul | Résultat attendu |
|---|---|---|---|
| **T01** nominal, année sans gel | aucun | gel 0, échaudage 0, pluie 30 × 4 = 120. `e` = -100 %, -100 %, -20 % : OK partout | `OK`, score **100**, récolte 30-04 |
| **T02** gel limite | 3-5 mars : `t_min -3, t_max 23, t_moy 10` | gel = 3 = limite : `e` = 0 : RISQUE. Score 100 × (1 - 0,3) | `RISQUE`, **70**, récolte 30-04 |
| **T03** canicule critique | 12-17 mars : `t_min 12, t_max 28, t_moy 20` | 6 jours chauds = 6 × 20 = 120 dj ; il reste 80 dj = 8 jours normaux. Floraison = 14 jours (12-03 au 25-03). Échaudage 6, limite 4 : `e` = +50 % : CRITIQUE (LETAL commence au-dessus de +50 %). Score 100 × (1 - 0,7). Remplissage 26-03 au 24-04 | `CRITIQUE`, **30**, récolte **24-04** |
| **T04** canicule létale | 12-18 mars, mêmes valeurs | 7 × 20 = 140 + 6 × 10 = 200 : Floraison = 13 jours (12-03 au 24-03). Échaudage 7 : `e` = +75 % : LETAL, règle éliminatoire | `LETAL`, score **0**, bloquant **Floraison**, pas de récolte |
| **T05** 2 valeurs manquantes | `t_max` vide les 20 et 21 mars | A7 (04/12) : ces 2 jours sont manquants pour tout, sans degré-jour. Floraison : 22 jours dont 20 complets : **90,9 %** = `AVEC_RESERVE` (86 à 92 %). Agrégat sur les jours présents : 0 | `OK`, **100**, complétude 90,9 % `AVEC_RESERVE`, récolte **2 mai** (+2 jours) |
| **T06** 4 valeurs manquantes | `t_max` vide du 20 au 23 mars | A7 : 24 jours dont 20 complets : **83,3 %** = `INSUFFISANT` (< 86 %) : le stade, donc le cycle, n'est pas évaluable | `NON_EVALUABLE`, pas de score |
| **T07** `t_moy` incohérente | 5 mars : `t_moy` vide ; 15 mars : `t_moy 20` (hors [5 ; 15]) | Remplacées par (5 + 15) / 2 = 10, donc aucun décalage. **2 anomalies** comptées | `OK`, 100, 2 anomalies, récolte 30-04 |
| **T08** non bouclé | tous les jours : `t_min 0, t_max 2, t_moy 1` | 1 dj par jour : la Levée (100 dj) se termine le 9 juin (jour 100) ; au jour 120, la Floraison n'a que 20 dj sur 200 | `LETAL` (convention A5), 0, bloquant **Floraison**, pas de récolte |
| **T09a** deux RISQUE | gel (comme T02) + pluie : 10 mm du 1er au 10 avril, 0 ensuite | Pluie 100 = limite : `e` = 0 : RISQUE. 100 × 0,7 × 0,7 | `RISQUE`, **49** |
| **T09b** poids EAU 1,5 | idem | Pénalité pluie 1,5 × 0,3 = 0,45. 100 × 0,7 × 0,55 | **38,5** |
| **T09c** poids EAU 4 | idem | 4 × 0,3 = 1,2, plafonné à 1 : facteur 0. La culture ne meurt pas, mais le score vaut 0 | **0** |
| **T10** `t_min > t_max` | 15 mars : `t_min 20`, `t_max 10` | Jour **manquant** : aucun degré-jour, 1 anomalie. Floraison du 12/03 au 01/04 (21 jours), complétude 20/21 = 95,2 % | `OK`, 100, récolte **1er mai**, 1 anomalie |
| **T11** jour absent | 15 mars : toutes les valeurs vides | Mêmes dates que T10, aucune anomalie (rien à contrôler) | `OK`, 100, récolte 1er mai |
| **T12** cycle d'automne, `PLAFOND` | culture `culture_ble_test.json` (plafond 10), semis 20/12/2045, `t_moy 12` plafonnée à 10 : 10 dj/jour ; gel les 5 et 6 janvier | Hiver 21/12 au 30/12 (100 dj), Montaison 31/12 au 14/01 (150 dj) : le cycle passe le 31/12. Gel 2 = limite 2 : `e` = 0, RISQUE | `RISQUE`, **70**, récolte 14-01 |

Tables pures (`attendus.json`) :
- **Niveaux** (16 lignes) : les 5 premières sont le tableau de la note §5.1 (3, 4, 6, 7 jours pour une limite de 4) ; les autres testent **les bornes** (-10 %, +25 %, +50 % pile) et le sens « minimum requis ».
- **Degrés-jours** (10 lignes) : `SIMPLE`, `PLAFOND` (température moyenne plafonnée : blé) et `MIN_MAX` (maïs), plancher à 0, plafond absent.
- **Fenêtre de semis** : 10 dates tous les 7 jours, deux blocs ≥ 80 séparés par un 60. On prend le plus long (142 à 163), on ne les fusionne pas.
- **Verdict** (10 lignes) : 80 inclus, 50 inclus, 70 % inclus, et la règle par horizon de la décision D2 (complétude de la simulation sous 93 % : elle ne vote pas).

## Ce que ce travail a fait apparaître dans la spec

Écrire des résultats attendus oblige à trancher. Voici ce que la note ne dit pas, avec la convention retenue **pour le jeu de tests**.
Les statuts `convention` dans `attendus.json` renvoient ici. **À valider par DATA, puis à écrire dans `noteConception`.**

| # | Trou | Convention retenue | Dans les tests |
|---|---|---|---|
| A1 | Le jour du semis accumule-t-il des degrés-jours ? | **Non** : le premier jour compté est le lendemain | Toutes les dates |
| A2 | Un stade se termine avec un surplus de degrés-jours : report ou perte ? | **Perdu**, pas de report | Évité : les séries sont construites sans surplus |
| A3 | Bornes des niveaux | **-10 %, +25 % : RISQUE ; +50 % : CRITIQUE** (c'est ce que dit le tableau de §5.1). `marge_rel_risque = 0,10` est une marge *sous* la limite, pas « l'écart à partir duquel on passe à RISQUE » (description de `02_donnees_reference.sql`, corrigée depuis) | `niveaux` |
| **A4** | **Marges absolues** | **Formule de l'auteur du référentiel**, déjà écrite dans `jimmy_data/tests/test_preparer_referentiel.py` : `e = A - S` (ou `S - A`), dans l'unité de l'agrégat ; OK si `e < -m_risque`, RISQUE si `e <= m_critique`, CRITIQUE si `e <= m_letal` ou si non éliminatoire, LETAL au-delà. C'est la règle relative sans la division par S : avec `m = marge relative x S` elle donne **exactement** les mêmes niveaux (testé). Ma première proposition lisait `m_risque` à l'envers ; une relecture indépendante l'a repérée. **Défaut connu** : `S = 0` et `A = 0` donnent RISQUE, d'où `seuil_stade = 0,5` pour « zéro jour toléré » | `niveaux` |
| A5 | Un cycle **non bouclé** n'a pas de valeur d'`issue` dans le contrat (§8 : `OK, RISQUE, CRITIQUE, LETAL, NON_EVALUABLE`) | **LETAL**, stade en cours bloquant, score 0, pas de récolte (il n'y a pas de récolte, donc la `proba_reussite` baisse) | T08 |
| A6 | Valeurs manquantes : on compte sur les jours présents, ou on extrapole ? Et `AVEC_RESERVE` change-t-il le verdict ? | **Pas d'extrapolation** ; `AVEC_RESERVE` n'est qu'un avertissement, le niveau est calculé normalement | T05 |
| A7 | `t_moy` hors bornes quand `t_min` ou `t_max` manque | Pas de contrôle possible : `t_moy` est gardée telle quelle | non testé |
| A8 | Fenêtre : deux blocs de même longueur | Celui qui contient le meilleur score, sinon le premier | non testé |
| A9 | Anomalies de `t_moy` : comptées sur quels jours ? | Seulement les jours **du cycle** (du lendemain du semis à la fin) | T07 |
| A10 | Cycles d'automne (semis N-1, campagne N) | Couverts par T12 (`culture_ble_test.json`, `PLAFOND`, cycle à cheval sur le 31/12) | T12 |
| A11 | Un jour sans la température nécessaire (absent, ou `t_min > t_max` devenu manquant) : degrés-jours ? | **Aucun degré-jour**, pas d'extrapolation. `t_min > t_max` rend `t_min`, `t_max` et `t_moy` du jour manquants et compte une anomalie (corrige l'incohérence entre le commentaire SQL D1 et la note §6) | T10, T11 |

**Le point A4** : la note ne donnait pas la formule, mais l'auteur du référentiel en avait écrit une dans ses tests. Elle est maintenant reprise ici, documentée et testée, y compris la continuité avec les marges relatives.

## Ce que ce jeu ne couvre pas (volontairement)
- La **synthèse entre modèles** (médiane, égalité → moins favorable) : déjà testée en SQL, `tests/sql/test_vues.sql`.
- Les **vraies cultures** et leurs seuils : le référentiel est encore `est_test = true`.
- Le **calage** des poids et des marges (T19).
- `MIN_MAX` et `PLAFOND` **dans un cycle** avec plafond atteint par `t_max` (seul T12 utilise `PLAFOND`) et plusieurs règles dans un même stade.
- Les agrégats `max_consecutifs`, `ENTRE` et la règle `LETAL` d'une règle non éliminatoire : à ajouter quand le moteur existe.
