# Moteur, précalcul et bilan hydrique : état au 04/12/2026

Le côté data du J2 : ce qui tourne, avec quelles hypothèses, et comment le relancer. L'état global (application comprise) est dans `docs/conception/avancement-j2.md` du dépôt application (branche `feature/j2-conception`).

## Commandes

| But | Commande (depuis la racine du dépôt) | Durée au 04/12 |
|---|---|---|
| Tests | `.venv/Scripts/python.exe -m pytest -q jimmy_data/tests` | 1 min 30, 289 passés |
| Régénérer le référentiel candidat | `.venv/Scripts/python.exe -m jimmy_data.outils.preparer_referentiel --donnees F:/jimmy-data` | 1 à 2 min |
| Précalcul France | `.venv/Scripts/python.exe -m jimmy_data.precalcul --donnees F:/jimmy-data` (options `--modeles`, `--points`, `--processus`) | 14 min (7 modèles × 6 399 points) |
| Script de chargement psql | `.venv/Scripts/python.exe -m jimmy_data.outils.charger_faits --sql <app>/sql/20_charger_faits.sql --faits <export> --sortie charger.sql` | environ 30 min de chargement |

Après chaque régénération, copier `F:/jimmy-data/reference/referentiel/candidat/referentiel_candidat.sql` dans `sql/04_referentiel_candidat.sql` du dépôt application.

## Moteur (`jimmy_data/moteur.py`)

- `simuler(serie, culture, semis, params, poids=None, eau=None)` simule tous les semis demandés d'un seul coup.
- Les fins de stade viennent du cumul des degrés-jours, trouvées par recherche dichotomique.
- Niveaux, de la règle à la culture :
  - niveau d'une règle : OK / RISQUE / CRITIQUE / LETAL, calculé en arithmétique entière à partir des marges relatives (paramètres) ou absolues (règle) ;
  - LETAL n'est possible que si la règle est éliminatoire ;
  - score = 100 × Π(1 − poids × pénalité), avec RISQUE 0,30 et CRITIQUE 0,70.
- Agrégats : `nb_jours`, `max_consecutifs`, `cumul`, `duree_cycle`, `satisfaction_eau`.

### `satisfaction_eau` (04/12, `32fee71`)

Pour chaque cycle, le moteur calcule ETR/ETM sur le stade, en millièmes, avec le bilan FAO-56 de `jimmy_data/bilan_hydrique.py` :

- **ETo :** formule de Hargreaves (FAO-56 éq. 52) et Ra selon la latitude du point. C'est la seule formule possible avec t_min, t_max et t_moy.
- **Coefficients de la culture :** Kc constant par stade (`Culture.kc`) et p (`Culture.p_eau`), lus dans `preparer_referentiel.EAU`.
- **Réserve utile :** celle du point, lue dans `reference/sol/reserve_utile_point_<SOURCE>.csv`, moyenne des communes du point d'après la carte INRAE (0-200 cm).
- **Réservoir :** plein au semis. La pluie compte entièrement, sans ruissellement.
- **Point sans réserve utile connue :** la règle n'est pas évaluée (niveau -1). Le cycle reste évaluable sur ses autres règles.
- **Jours manquants :** un jour sans donnée laisse le réservoir inchangé et compte comme manquant dans la complétude.

Tests : `test_eau_seche_risque_humide_ok`, `test_eau_sans_reserve_utile_non_evaluee` et `test_eau_grande_reserve_retarde_le_stress` dans `tests/test_moteur.py`. S'y ajoutent les valeurs FAO-56 de `tests/test_bilan_hydrique.py` (exemple 8 : Ra = 32,2).

## Règles d'eau : seulement là où un seuil est sourcé (décision E2 du 04/12)

| Culture | Règle | Source | Statut |
|---|---|---|---|
| Tournesol | `EAU_VEGETATIVE`, stade 2 (levée → floraison), ETR/ETM ≥ 0,7, `min_requis`, marges absolues (0 ; 0,7 ; 0,7) : RISQUE en dessous de 0,7, jamais CRITIQUE | Terres Inovia, via Terre-net (24/06/2026) : « plus de 70 % des besoins en eau couverts sur la phase végétative : pas de conséquence » ; « pertes de l'ordre de 30 % » à 50 % ou moins | lien testé le 04/12, **non relu par une personne** |
| Blé, maïs | aucune | aucun seuil trouvé | la page affiche « Moins précis » |

Valeurs supposées (non lues dans une source) : Kc du tournesol 0,72 au stade 2 et 0,82 au stade 3 (moyennes tirées du tableau 12 de FAO-56 : ini 0,35, mi 1,0-1,15, fin 0,35).

Contrôle (modèle CMCC_CM2_VHR4, semis au 20 avril) :

| Point | RU | 1991-2020 : médiane / minimum | 2031-2050 : médiane / minimum | Années sous 0,7 |
|---|---|---|---|---|
| Auch (P_43.60_0.60) | 113 mm | 1,00 / 0,77 | 0,99 / 0,78 | 0 |
| Melun (P_48.50_2.60) | 118 mm | 0,97 / 0,77 | 0,94 / 0,77 | 0 |

## Blé resourcé (décision B5, E3, `0d639c8`)

Trois stades au lieu de quatre (sources ouvertes, liens testés le 04/12) :

| Stade | Degrés-jours (base 0) | Source |
|---|---|---|
| Semis → épi 1 cm | 950 | ARVALIS 2022 : 650 à 1250 °C·j, milieu de fourchette |
| Épi 1 cm → épiaison | 670 (épiaison à 1620 depuis le semis) | INRAE Clermont, UMR 1095 (Étoile de Choisy, 2012) |
| Épiaison → maturité physiologique | 780 | ARVALIS : 780 °C·j après l'épiaison |

Le stade « 2 nœuds » n'a pas de source primaire : il est fusionné dans la montaison, qui garde la même règle de gel à −4. GEL_FLORAISON et ECHAUDAGE passent au stade 3. Le P90 semis-maturité passe de 308 à 286 jours.

## Reste à faire côté data

- Relire les sources du blé et de la règle d'eau. `verifie_par` reste vide tant qu'une personne ne les a pas ouvertes.
- Tournesol, règle CHALEUR (E5) : **plafonnée à RISQUE** (décision du 04/12 au soir). `plafond_risque=True` dans `REGLES`, appliqué par `plafonner_risque` : marges absolues (S − 10 % ; 365 ; 365), donc OK puis RISQUE, jamais CRITIQUE. Test : `test_plafond_risque_jamais_critique`. Il reste à recalculer la France, recharger la base et vérifier Auch.
- Seuils d'eau du blé et du maïs : à chercher. Faute de seuil, rien n'est branché.

## Calage du maïs, étape eau, rejoué avec Schauberger RAW (04/12/2026)

- **Pourquoi :** les sorties de `explorer_calage_mais_eau` dataient du 01/12, avant le passage à RAW (03/12, `64077e3`). Le choix « poids eau ≥ chaleur » (R6) reposait donc sur l'ancien fichier, qui retirait les pires années.
- **Commande :** `python -m jimmy_data.outils.explorer_calage_mais_eau --donnees F:/jimmy-data --lib <dossier scikit-learn>`. scikit-learn est installé à part (`pip install --target`), hors requirements. Durée : environ 12 min.
- **Résultat :** voir `points-ouverts.md` R6. L'eau reste meilleure que la chaleur pour prédire les pertes de maïs (+0,11 d'AUC, intervalle loin de 0), comme avant. Le contrôle irrigué / non irrigué n'est pas net. Aucun poids n'est changé.
