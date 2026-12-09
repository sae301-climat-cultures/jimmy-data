# Plan : seuils par stade et calage du score sur les rendements

FLORA2050 (SAÉ 3.01, groupe FA2). Pôle DATA, le 01/12/2026. **Le plan (§3) a été écrit pour être discuté ; le calage
exploratoire du maïs est fait (§6 à §10).** Le référentiel n'est pas modifié : `referentiel_candidat.sql` garde ses
valeurs, toutes `est_test = true`. Les chiffres cités viennent de documents lus (voir §2) ou de nos essais ; ce qui
n'a pas été lu est signalé.

**Où on en est (résumé, détail au §9)**
- Fait sur le maïs : calage par stade (§6), contrôle de l'année (§7), eau (§8), forme de la règle (§11). Rien sur blé, tournesol, colza. **Sources de chaque choix : §12 et §13 (recherche vérifiée) ; bilan hydrique et seuils sourcés : §14.**
- Fixé : seuls les choix de méthode d'exploration (§10). **La forme de la règle n'est pas fixée** (§4, point 1).
- Ce que les essais indiquent : règle par stade, nombre de jours (pas de degrés cumulés), eau au moins aussi
  importante que la chaleur, score indicatif (AUC entre départements d'une même année : 0,6 à 0,7).

## 1. Le problème, en deux questions qui n'en font qu'une

Le contrat fixe des règles **par stade phénologique** (`regle_stade`) et un score par culture (`profil_score`),
dans le but de calculer **la période de semis la plus propice** et un **score adapté à chaque culture**.
Deux valeurs manquent de source :

1. `seuil_stade` : combien de jours de stress un stade tolère. Dans `referentiel_candidat.sql`, c'est une valeur
   « normale sur 1991-2020 » (dépassée par un cycle sur dix) : elle décrit le climat, pas la plante.
2. `profil_score.poids` : la sensibilité de la culture à chaque famille de stress (FROID, CHALEUR, EAU, CYCLE),
   à obtenir par calage sur les rendements passés.

Hypothèse de travail : les deux se règlent ensemble. Un stade plus stressé donne moins de rendement, donc on
calibre le nombre de jours tolérés et le poids de chaque famille sur la même relation stress → rendement.

## 2. Ce que la littérature apporte (et ce qui n'a pas été lu)

| Source | Lu | Ce qu'on en retient |
|---|---|---|
| Le Roux et al. 2024, *Sci. Rep.* (blé, France) | texte principal ; **pas le tableau S1** | Même architecture que nous : phases, indicateur brut, normalisation 0-1 par fonction de réponse (sigmoïde ou exponentielle). Seuils tirés de la littérature, **pas calés sur les rendements** ; poids identiques entre risques ; eau = quantile 1 de 1991-2020. Les auteurs disent que les aléas précoces se compensent et les tardifs non : poids différents par stade |
| Aubry et al. 2025, *Eur. J. Agron.* | texte lu en grande partie | Seuils thermiques du blé très incohérents d'une étude à l'autre ; 25 °C contre 27 °C au remplissage change le nombre de jours de stress de 45 % ; recommande des fourchettes, pas des seuils uniques |
| Schauberger et al. 2021, *Agric. For. Meteorol.* | texte lu | Perte = rendement ≥ 10 % sous la tendance (LOESS par département). Variables **mensuelles**, pas par stade. « Jours tolérés » calés sur les rendements par la méthode des chances de perte au moins doublées (maïs : jours > 30 °C en juin > 5,4 ; juillet > 8,7 ; août > 14,2). Les seuils changent entre 1959-1988 et 1989-2018. Pas d'interaction température × pluie retenue |
| Même article, AUC hors échantillon (une année laissée de côté) | tableau lu | maïs 0,72-0,76 ; tournesol 0,72-0,74 ; blé d'hiver 0,64-0,71 ; **colza d'hiver 0,58-0,60** (0,5 = hasard). Le forêt aléatoire a une AUC de 1,00 sur ses propres données : surapprentissage |
| Zhu et al. 2021, *Earth's Future* | méthodes et résumé | Cible = choc de rendement (10 % d'anomalies relatives les plus basses), forêt aléatoire sur 20 variables (5 types × 4 stades), SHAP. AUC > 0,85 en validation à 5 plis (**non vérifié** : les plis séparent-ils les années ?). Les huit modèles de culture testés ratent l'excès d'eau |
| Hawkins et al. 2013, *Glob. Change Biol.* (maïs, France) | résumé et ajustement du seuil | Seuil optimal 32 °C pour compter les jours chauds ; le **simple comptage de jours** s'ajuste mieux que les degrés cumulés (optimal 26,5 °C). Poids de la pluie en baisse depuis les années 1960 (irrigation) |
| Magno Massuia de Almeida et al. 2022, *Eur. J. Agron.* (colza) | manuscrit lu | Stades en degrés-jours après floraison, jours > 25 et > 30 °C. R² du rendement : 9,2 % (indicateur cumulé), 13,4 % (par stade), 54,5 % avec interactions, **sur 26 environnements, sans test hors échantillon** : à ne pas retenir comme preuve |
| Schlenker et Roberts 2009 | résumés seulement | Réponse non linéaire du rendement à la température ; effets fixes par comté. À contrepoids de Hawkins sur le comptage contre le cumul |
| Ceglar et al. 2020, *Environ. Res. Lett.* (maïs et blé, France depuis 1900) | texte lu en partie | Les régressions climat → rendement par département n'expliquent pas la même part de variabilité selon l'époque : forte au début du siècle, creux entre 1950 et 1980. Pour le maïs, l'effet de la température d'été est important avant 1950, quasi nul de 1950 aux années 1990, puis de nouveau important : **la sensibilité n'est pas stationnaire**. Les deux approches sous-estiment les fortes anomalies négatives après 1960 |
| Waqas et al. 2021, *Plants* (revue, maïs) | tableau 2 lu | Pertes de rendement publiées par stade : floraison femelle +6 °C de température de couvert pendant 3 jours : -13 % ; remplissage 35 °C : -31 % (Chine) ; avant et après floraison 33-36 °C : -10 à -45 % (Argentine) ; panicule 30-38 °C pendant 15 jours : -14 à -17 % ; remplissage 28-32 °C : -10 % (États-Unis) ; stades reproducteurs, chaque degré au-delà de 30 °C : -1 à -1,7 % (Afrique). Valeurs hétérogènes, utiles comme contrôle d'ordre de grandeur |
| Caubel et al. 2015 et 2018 | **résumés collés seulement ; textes inaccessibles** (HAL sans fichier, ISTEX et bibliothèque universitaire sans accès) | Méthode des indicateurs écoclimatiques ; maïs et colza en France. Textes complets à obtenir |

### Base de seuils d'Aubry (`Dataset.csv`, analysée le 01/12/2026)

1 135 seuils, 121 références, six indicateurs : Tn (froid, 455), Tx (chaleur, 307), Topt (219), LTn (létal, 97),
HNT (49), LTx (8). Origine : **Hypothèse 517 (46 %)**, environnement contrôlé 267, revue 146, essai au champ 118,
non renseigné 87. Encodage latin-1, séparateur `;`.

Restreinte au **blé d'hiver, Europe ou valeur générale** : 32 références, et sur Tn, Tx et LTn **194 seuils sur 257
sont des hypothèses**. Sans les hypothèses, il reste souvent 1 à 7 valeurs par case, parfois aucune :

| Seuil, blé d'hiver | Toutes origines (n ; médiane ; plage) | Sans hypothèse (n ; médiane) | Notre référentiel candidat |
|---|---|---|---|
| Tx remplissage | 23 ; 30 ; 25-40 | 6 ; 32 | 25 (ARVALIS) |
| Tx floraison | 23 ; 29,9 ; 25-35 | 3 ; 32 | |
| Tn floraison | 17 ; 0 ; -6 à 13 | 7 ; -4 | -4,5 (STICS) ; 0 (ARVALIS) |
| Tn montaison (élongation) | 12 ; 0 ; -4 à 12 | 2 ; 3,5 | -4 (ARVALIS) |
| LTn tallage | 9 ; -13 ; -29 à -4 | 6 ; -7 | -25 (`tletale` STICS) |

Lecture : nos valeurs tombent dans les plages publiées, mais **les médianes diffèrent de nos choix**. Le seuil de
25 °C au remplissage est le bas de la fourchette (premier quartile), pas son centre. La base confirme que le
seuil unique est incertain, mais elle ne tranche pas : presque tout est hypothèse. Les cases sans valeur
mesurée (LTn à la montaison, à la floraison, au remplissage) sont vides.

### 2 bis. Tableau S1 de Le Roux (blé d'hiver, France) : une réponse en fonction de la dose

Chaque indicateur est normalisé de 0 à 1 par une sigmoïde `y = 1 / (1 + exp((a - x) / b))` ou une exponentielle
modifiée `y = min(a · exp(b · x), 1)`. Seuils tirés de la littérature, jamais calés sur les rendements.

| Période (BBCH) | Effet | Indicateur et seuil | Fonction et coefficients | Effet décrit |
|---|---|---|---|---|
| Semis → levée (00-09) | gel | jours Tn < -5 °C | exp. a=0,1 ; b=3,5 | quasi nul 1 jour, létal 5 jours |
| | excès d'eau | jours > 30 mm | exp. a=0,026 ; b=6,63 | moyen 2 jours, létal 5 jours |
| | froid | jours Tmoy < 2 °C | sigmoïde a=9 ; b=-2 | fort de 5 à 12 jours |
| Levée → épi 1 cm (10-30) | gel | jours Tn < -8 °C | exp. a=0,04 ; b=6 | quasi nul 4 à 6 jours |
| | froid | jours Tmoy < 5 °C | exp. a=0,51 ; b=1,31 | moyen dès 10 jours |
| | déficit d'eau | cumul (pluie - ETP) | sigmoïde a=290 ; b=40 | chute sous 290 mm |
| Épi 1 cm → dernière feuille (31-39) | gel | jours Tn < -5 °C | sigmoïde a=2,8 ; b=-0,5 | chute après 2 jours, nul à 5 |
| | froid | jours Tn < 4 °C | exp. a=0,55 ; b=1,23 | 0,6 à 10 jours |
| | nuits chaudes | jours Tn > 12 °C | sigmoïde a=20 ; b=-4 | faible 10, moyen 20, fort 40 |
| Dernière feuille → floraison (40-64) | chaleur | jours Tx > 30 °C | sigmoïde a=3 ; b=-0,5 | nul dès 5 jours |
| | très froid | jours Tmoy < 0 °C | exp. a=0,09 ; b=2,1 | chute dès 1 jour, nul à 5 |
| | déficit d'eau | cumul (pluie - ETP) | sigmoïde a=-140 ; b=40 | chute sous -140 mm |
| Floraison → maturité (65-89) | chaleur | jours Tx > 30 °C | sigmoïde a=2,8 ; b=-0,5 | chute dès 2 jours, nul à 5 |
| | très froid | jours Tn < -2 °C | sigmoïde a=2,8 ; b=-0,5 | chute dès 2 jours, nul à 5 |
| | déficit d'eau | cumul (pluie - ETP) | sigmoïde a=-320 ; b=40 | chute sous -320 mm |

À retenir pour notre débat :
- Le seuil de chaleur du remplissage est **30 °C** avec une tolérance de 2 à 5 jours. Notre candidat prenait
  25 °C avec 23 jours (`seuil_stade` « normal »). Les deux ne décrivent pas la même chose.
- Le gel dépend du stade : -5 °C à la levée, -8 °C ensuite (endurcissement), -5 °C à la montaison, -2 °C après
  la floraison. Les tolérances sont de 1 à 5 jours : bien plus courtes que nos valeurs « normales ».
- Les règles d'eau sont des **bilans cumulés** avec un seuil par stade, pas des comptages de jours secs.
- Phénologie : photo-vernal, base 0 °C, variété Talent, semis le 15 octobre (erreur moyenne 4 à 6,5 jours aux
  stades épi 1 cm, dernière feuille et floraison).

## 3. Plan proposé (étapes 1 et 2 de calage du maïs faites : voir §6 à §8)

**Étape 0, décisions** : voir §4. Rien ne démarre avant.

**Étape 1, données.**
- Rendements : jeu Schauberger et al. 2022 (96 départements, 1900-2018, CC BY 4.0), complété par Agreste après
  2018. Valeurs jusqu'en 1988 numérisées à la main, avec filtrage des aberrants.
- Climat : SAFRAN-ISBA (SIM2) quotidien, **1990 à 2025** dans `brut/safran/` (fichiers `QUOT_SIM2_<année>.csv.gz`,
  non encore convertis en séries). Colonnes utiles : T, ETP, PRELIQ, PRENEI, SSI et DLI (rayonnement), **SWI,
  WG_RACINE, DRAINC, RUNC** (humidité du sol, drainage, ruissellement : de quoi décrire l'excès d'eau que les
  modèles de culture ratent), TINF_H et TSUP_H. Le recouvrement avec les rendements est de 1990 à 2018 (29 ans)
  avec Schauberger, et jusqu'à 2025 avec Agreste (36 ans). Avant 1990 : SIM2 existe chez Météo-France
  (à télécharger).
- Phénologie : dates des stades par maille, avec le modèle photo-vernal de Le Roux ou des cumuls de degrés-jours
  (nos cumuls STICS ne se recopient pas, voir `verification-referentiel-cultures.md` §3 bis).

**Étape 2, calage du maïs (culture la mieux outillée).**
- Anomalie de rendement : écart à la tendance LOESS par département (comme Schauberger et Ben-Ari).
- Variables : jours > seuil et degrés cumulés au-dessus du seuil, **par stade**, les deux testés (Hawkins contre
  Schlenker). Gel, chaleur, pluie, ETP.
- Modèles : régression avec effets fixes par département, et forêt aléatoire + SHAP en comparaison.
- Validation : année laissée de côté **et** département laissé de côté. Comparer 1959-1988 et 1989-2018 si les
  données le permettent.
- Sorties : `seuil_stade` par règle (jours dont le dépassement double les chances de perte), poids par famille.

**Étape 3, blé et tournesol**, avec les mêmes outils. **Colza** : seulement si l'AUC hors échantillon dépasse un
seuil à fixer (Schauberger : 0,58-0,60). Sinon, seuils physiologiques sans calage.

**Étape 4, restitution** : mise à jour de `referentiel_candidat.sql`, de `regles_candidates.csv` et de la note
`docs/referentiel-en-base.md` ; les valeurs restent `est_test = true` tant que personne ne les relit.

## 4. Questions à trancher

1. **Forme de la règle : décidé le 01/12/2026, aucune forme n'est conservée d'avance.** On reconstruit les règles
   avec ce qu'on a appris, que ce soit à deux niveaux, un indice continu 0-1 (Le Roux) ou autre chose. Critère :
   la forme la plus juste, testée sur les rendements. On ne se ferme sur rien pour l'instant, le contrat s'adaptera.
2. **Cible du calage.** Anomalie de rendement continue, ou « choc » sous un percentile (Zhu) / perte ≥ 10 %
   (Schauberger) ?
3. **Seuil du jour : fourchette ou valeur ?** Aubry recommande des fourchettes. Les propager jusqu'au verdict
   (un verdict avec incertitude) ou choisir une valeur centrale ?
4. **Période de calibration.** 1991-2018 avec ce que nous avons, ou aller chercher SAFRAN 1959-1990 ? La
   sensibilité change avec le temps (Schauberger), donc plus long n'est pas forcément mieux.
5. **Ambition réaliste.** Avec une AUC d'environ 0,7, le score reste indicatif. Faut-il l'afficher ainsi, et
   renoncer au calage pour le colza ?
6. **Semis.** Les rendements observés correspondent aux dates de semis habituelles : le calage ne valide pas
   les effets d'un décalage fort du semis. À signaler dans l'application.

## 5. Ressources : obtenues et manquantes (01/12/2026)

Obtenues :
- **Tableau S1 de Le Roux** : `brut/modeles/leroux_s1/41598_2024_58826_MOESM1_ESM.docx` (voir §2 bis).
- **Rendements Schauberger** (GFZ, doi 10.5880/PIK.2021.001, CC BY 4.0) : `brut/rendements_schauberger/`. Fichiers
  `FILTERED` et `RAW` par culture (maïs, blé d'hiver, tournesol, colza d'hiver…), colonnes
  `department;year;yield;area;production` (**noms de départements**, pas de codes ; rendement en t/ha). Depuis 1960 :
  maïs et blé d'hiver sur 93-95 départements par décennie, colza d'hiver 75-92, tournesol 49-87 (peu avant 1980).
- **SAFRAN-ISBA 1990-2025** : déjà dans `brut/safran/`.
- Base de seuils d'Aubry : `brut/modeles/litterature_aubry/`.

Préparé le 01/12/2026 (`python -m flora_data.outils.preparer_calage`, tests dans `test_calage.py`), dans
`reference/calage/` :
- `climat_departement_quotidien.parquet` : 96 départements × 1990-2025 (1 262 304 lignes, aucune valeur absente),
  `t_min`, `t_max`, `t_moy`, `precip`, moyenne des mailles SAFRAN des communes. **Limite** : la moyenne d'un
  département lisse les extrêmes. Les variables d'eau sont dans un second fichier (voir plus bas).
- `eau_departement_quotidien.parquet` (`preparer_calage_eau.py`, 01/12/2026) : mêmes 96 départements × 1990-2025
  (1 262 304 lignes, aucune valeur absente) : `etp`, `swi`, `drainage` (DRAINC), `ruissellement` (RUNC),
  `wg_racine`, relues dans les 36 fichiers bruts SIM2 (environ 1 min 30 en tout), même rattachement des communes
  aux points de grille. Contrôle de vraisemblance : SWI moyen de juillet-août 0,22 en 2003 et 0,20 en 2022
  (années sèches) contre 0,39 en 2002 et 0,45 en 2012.
- `rendements_<culture>.csv` (maïs, blé d'hiver, tournesol, colza) : Schauberger jusqu'en 2018, Agreste après.
  Le recoupement 2010-2018 est cohérent pour le blé (corrélation 0,999), le colza (0,998) et le tournesol (0,978).
  **Pour le maïs, il l'est moins (0,887)** : dans 108 couples sur 793, surtout dans le Sud, Agreste « maïs grain »
  compte 10 à 20 % de surface en moins que Schauberger « maïs total ». Pour éviter une marche artificielle en
  2019, le rendement Agreste de 23 départements est ramené à la définition de Schauberger (rapport médian du
  recoupement), et ces lignes sont marquées `AGRESTE_RECALE` (161 lignes). À réexaminer si on s'y fie.

Manquantes :
- **Caubel et al. 2015 et 2018** : les versions déposées existent sur HAL (hal-01806201 et hal-01806722), mais
  HAL bloque les téléchargements automatiques (contrôle anti-robot). À télécharger dans un navigateur :
  https://hal.science/hal-01806201 et https://hal.science/hal-01806722. OpenAlex les signale comme versions soumises ;
  il est possible que le fichier ne soit pas public.
- SIM2 avant 1990 (si on veut une période de calibration plus longue).
- ~~ETP, SWI, drainage et ruissellement de SIM2 par département~~ : obtenus le 01/12/2026 (§8).

## 6. Premiers résultats : calage du maïs grain (01/12/2026, exploratoire)

Outil `explorer_calage_mais.py` (scikit-learn, non ajouté aux dépendances). 2 444 couples département × année (rejoué le 03/12 avec Schauberger RAW et une tendance sans l'année évaluée ;
avant : 2 356 couples, 18,1 % de pertes), 68 départements cultivant le maïs (surface médiane ≥ 3 000 ha), 1990-2025.
Perte = rendement ≥ 10 % sous la tendance quadratique du département : 20,6 % des cas. Stades en degrés-jours depuis un semis fixe au 20 avril
(levée 85, floraison 780-1080, maturité 1800 ; depuis le 04/12/2026, `CALENDRIERS` est à 80 et 1850, Lorgeou 2005 :
ces résultats n'ont pas été rejoués). Validation : une année laissée de côté, ou un bloc de départements
(6 blocs géographiques).

**Pouvoir de prédiction hors échantillon (AUC, 0,5 = hasard)**

| Jeu de variables | Régression logistique : année / bloc | Forêt aléatoire : année / bloc |
|---|---|---|
| Cumul sur le cycle (jours ≥ 32 °C, pluie) | 0,752 / 0,752 | 0,744 / 0,741 |
| Par stade (jours ≥ 32 °C, pluie, gel) | 0,776 / 0,795 | 0,789 / 0,811 |
| Par stade, degrés au-delà de 32 °C au lieu de jours | 0,774 / 0,794 | 0,784 / 0,807 |
| Par stade, quatre seuils de chaleur | 0,755 / 0,786 | 0,784 / 0,806 |
| Chaleur seule / pluie seule | 0,760 / 0,773 et 0,741 / 0,754 | |

(Tableau rejoué le 03/12 ; les différences et intervalles ci-dessous datent de la première version, ordre de grandeur.)

Ce que les comparaisons disent (différence d'AUC, intervalle à 95 % par rééchantillonnage des années) :
- **Par stade contre cumul sur le cycle** : +0,024 (de -0,001 à 0,060) en laissant une année de côté, **+0,043
  (0,014 à 0,070)** en laissant un bloc de départements. Avec la forêt aléatoire : +0,055 et +0,077, intervalles
  au-dessus de 0. Le gain est réel mais modeste, ce qui rejoint Magno (colza) et Le Roux.
- **Degrés au-delà du seuil contre nombre de jours** : aucune différence (-0,003 ; de -0,015 à 0,006). Le simple
  comptage suffit, comme chez Hawkins. Mon idée du cumul de degrés ne se confirme pas pour le maïs.
- **Plusieurs seuils de chaleur à la fois** : **moins bon** (-0,026 ; de -0,055 à -0,006). Plus de variables
  n'aident pas, elles surajustent.
- **Chaleur seule contre pluie seule** : indiscernables (+0,008 ; de -0,053 à 0,068).
- Ordre de grandeur cohérent avec Schauberger (maïs, une année laissée de côté : 0,72-0,76). Le score restera
  indicatif.

**Taux de perte selon le nombre de jours chauds (moyenne départementale, 1990-2025)**

| Fenêtre et seuil | ≥ 1 jour | ≥ 3 jours | ≥ 5 jours |
|---|---|---|---|
| Floraison, Tx ≥ 32 °C (perte avec / sans) | 30 % / 9 % | 48 % / 14 % | 59 % / 17 % |
| Floraison, Tx ≥ 36 °C | 60 % / 16 % (n = 118) | | |
| Remplissage, Tx ≥ 32 °C | 25 % / 10 % | 33 % / 12 % | 37 % / 15 % |

Un seul jour à 32 °C ou plus en moyenne départementale pendant la floraison triple à peu près le risque de perte
(rapport des chances 4,4). Ces chiffres sont des **jours tolérés très bas** : on est loin des 23 jours de mon
référentiel candidat, mais proche des tolérances de 2 à 5 jours de Le Roux.

**Coefficients standardisés (régression, jeu « par stade »)** : pluie à la floraison -0,78 (peu de pluie à la
floraison = plus de risque), jours ≥ 32 °C à la floraison +0,41, au remplissage +0,34, en végétatif +0,21, pluie
au remplissage -0,20, gel au semis +0,14. Chaleur et sécheresse sont liées : ces coefficients ne séparent pas
vraiment leurs effets.

**Stabilité dans le temps** : le nombre moyen de jours ≥ 32 °C à la floraison passe de 0,61 (1990-2004) à 0,97
(2005-2025). L'effet d'un jour chaud au remplissage est plus marqué sur la période récente (rapport des chances
4,0 contre 1,7 pour au moins un jour), ce qui va dans le sens de Ceglar (sensibilité non stationnaire).

**Limites de ces essais**
- Moyenne départementale : elle lisse les extrêmes (un jour ≥ 36 °C est rare à cette échelle). Les seuils ne se
  transposent pas tels quels à un point.
- Semis fixé au 20 avril partout, alors que les semis sont plus précoces dans le Sud (Caubel) : fenêtres décalées.
  20 % des cycles n'atteignent pas la maturité avant le 31 octobre (coupés à cette date).
- La tendance de rendement est ajustée sur toutes les années, y compris celle laissée de côté : légère fuite.
- Les chances de perte mélangent l'effet d'une année chaude pour tous (2003, 2019, 2022) et l'effet propre de la
  chaleur : l'année est contrôlée au §7, l'irrigation au §8 (échantillons non irrigué et irrigué).
- Eau : pluie seulement dans cette section ; ETP, SWI et excès d'eau au §8.
- Un seul modèle de perte (≤ -10 %), pas de test d'une cible continue.

## 7. Étape 1 : contrôle de l'année (01/12/2026, exploratoire)

**Pourquoi.** Les résultats du §6 mélangent deux choses : une année chaude pour tous (2003, 2019, 2022) et l'effet
propre de la chaleur sur la plante. Le modèle peut « prédire » une perte parce qu'il reconnaît une année chaude.

**Méthode** (`explorer_calage_mais_annee.py`, mêmes 2 356 couples que §6).
- Chaque variable (jours chauds, pluie, gel…) et l'anomalie de rendement perdent la moyenne de leur année (tous les
  départements confondus). Il reste : « ce département est-il plus chaud que les autres cette année-là, et perd-il
  davantage ? ».
- Cible centrée : « perte relative » = anomalie du département inférieure de 10 points ou plus à l'anomalie
  moyenne de l'année (10,8 % des cas, contre 18,1 % pour la perte absolue).
- Deux mesures : AUC groupée, et **AUC calculée année par année puis moyennée** (entre départements d'une même
  année : c'est la mesure propre à cette étape). Validation : année laissée de côté, ou bloc de départements.
- Intervalles : 2 000 tirages des 36 années sur la différence d'AUC par année.

**AUC moyenne par année, régression logistique, validation année / bloc**

| Jeu de variables | Brut (cible : perte) | Centré (cible : perte relative) |
|---|---|---|
| Cumul sur le cycle (jours ≥ 32 °C, pluie) | 0,603 / 0,590 | 0,569 / 0,549 |
| Cumul sur le cycle, degrés au lieu de jours | 0,599 / 0,587 | 0,570 / 0,552 |
| Chaleur seule, par stade | 0,590 / 0,571 | 0,574 / 0,550 |
| **Par stade (jours ≥ 32 °C, pluie, gel)** | 0,626 / 0,608 | **0,619 / 0,602** |
| Par stade, degrés au lieu de jours | 0,628 / 0,610 | 0,624 / 0,611 |
| Par stade, quatre seuils de chaleur | 0,611 / 0,578 | 0,611 / 0,609 |
| Pluie seule, par stade | 0,610 / 0,593 | 0,610 / 0,593 |

Forêt aléatoire, centré, année / bloc : cumul 0,522 / 0,524 ; par stade 0,638 / 0,610 ; pluie seule
0,608 / 0,605. AUC groupée (régression, année laissée de côté) pour « par stade » : 0,767 en brut, 0,636 centré.
**Le 0,77 du §6 baisse de 0,15 une fois l'année retirée** : une grande partie venait de la reconnaissance des
années chaudes.

**Comparaisons** (différence d'AUC moyenne par année ; intervalle à 95 %)

| A contre B | Année | Bloc |
|---|---|---|
| Par stade contre cumul, régression, centré | +0,050 (−0,007 à 0,105) | +0,053 (0,000 à 0,107) |
| Par stade contre cumul, forêt, centré | **+0,116 (0,066 à 0,168)** | **+0,085 (0,041 à 0,128)** |
| Par stade contre cumul, régression, brut | +0,022 (−0,015 à 0,060) | +0,018 (−0,014 à 0,049) |
| Degrés contre jours, centré | +0,006 (−0,011 à 0,022) | +0,009 (−0,009 à 0,027) |
| Quatre seuils contre un seul, centré | −0,008 (−0,065 à 0,038) | +0,007 (−0,054 à 0,058) |
| Chaleur seule contre pluie seule, centré | −0,035 (−0,099 à 0,028) | −0,043 (−0,108 à 0,020) |

**Lecture.** (1) Il reste un signal entre départements d'une même année, modeste (AUC 0,62). (2) Le gain du calage
par stade tient, nettement avec la forêt, de façon incertaine en régression. (3) Jours contre degrés, un seuil
contre quatre : toujours aucune différence. (4) **La pluie seule fait aussi bien que la chaleur seule** : la chaleur
n'est pas plus informative que l'eau entre départements.

**Niveau national (36 années, corrélation de Spearman avec l'anomalie nationale moyenne)** : jours ≥ 32 °C à la
floraison −0,60 ; au remplissage −0,47 ; sur le cycle −0,62 ; degrés sur le cycle −0,59 ; pluie à la floraison
+0,68 ; au remplissage +0,34 ; sur le cycle +0,59 ; gel avant la floraison −0,19 (non significatif).

**Jours tolérés à année égale** (rapport des chances de Mantel-Haenszel : au moins c jours chauds contre moins de c,
comparaison faite année par année ; cible perte relative, entre parenthèses la perte absolue).

| Fenêtre, Tx ≥ 32 °C | ≥ 1 jour | ≥ 2 | ≥ 3 | ≥ 5 | ≥ 8 |
|---|---|---|---|---|---|
| Floraison | 2,02 (2,21) | 2,66 (2,67) | 3,15 (2,51) | 4,54 (3,38), 8 années seulement | |
| Remplissage | 1,38 (2,16) | 2,09 (2,37) | 2,36 (2,09) | 1,92 (1,36) | 1,76 (1,62) |

Au remplissage, pour au moins 1 jour : 0,81 en 1990-2004 et 1,73 en 2005-2025 (perte absolue 1,11 contre 3,05) :
l'effet récent est plus fort, ce qui va dans le sens de Ceglar.

**Ce qu'on garde.** Le seuil de tolérance à la floraison tient (1 jour double les chances de perte, 3 jours les
triplent) : 0 à 3 jours, comme au §6. Au remplissage, il est moins net. Règle par stade et nombre de jours
confirmés.

**Limite propre à cette étape.** Retirer l'année supprime aussi une vraie partie du signal (une canicule
nationale). Si un effet avait disparu, on n'aurait pas pu conclure qu'il n'existe pas. Les résultats sont donc
plutôt pessimistes pour la chaleur.

## 8. Étape 2 : l'eau (humidité du sol, ETP, drainage, ruissellement) et test sur maïs non irrigué (01/12/2026)

**Pourquoi.** Aux §6 et §7, l'eau se limitait à la pluie, un mauvais indicateur de l'eau disponible, et la pluie
seule faisait aussi bien que la chaleur seule.

**Variables d'eau par département et par stade** (`explorer_calage_mais_eau.py`, mêmes fenêtres de stade que §6) :
- `swi_moy`, `swi_min` : humidité du sol (SWI) moyenne et minimale sur le stade ;
- `sec` : jours de SWI < 0,4 ; `tressec` : jours de SWI < 0,2 ; `sature` : jours de SWI > 0,9 ;
- `etp`, `bilan` (pluie − ETP), `drain` (drainage cumulé), `ruis` (ruissellement cumulé).

**Échantillons** (même méthode centrée que §7, régression logistique et forêt, mêmes validations).

| Échantillon | Lignes | Départements | Années | Perte | Perte relative |
|---|---|---|---|---|---|
| Long : Schauberger + Agreste, tendance quadratique | 2 356 | 68 | 36 | 18,1 % | 10,8 % |
| Maïs grain **non irrigué** (Agreste), tendance linéaire | 1 168 | 73 | 16 | 30,5 % | 20,3 % |
| Maïs grain **irrigué** (Agreste), tendance linéaire | 606 | 38 | 16 | 10,4 % | 5,8 % |

Agreste 2010-2025 : surface médiane ≥ 1 000 ha et au moins 12 années par département. Tendance linéaire car 16
années seulement. L'échantillon irrigué sert de témoin : l'eau doit y peser moins.

**AUC moyenne par année, centré, validation année (régression) ; entre parenthèses : bloc**

| Jeu de variables | Long | Non irrigué | Irrigué |
|---|---|---|---|
| Chaleur seule (jours ≥ 32 °C × 3 stades) | 0,574 (0,550) | 0,647 (0,624) | 0,475 (0,399) |
| Pluie seule | 0,610 (0,593) | 0,637 (0,647) | 0,596 (0,617) |
| **Eau simple** (SWI moyen × 3 stades, jours secs × 2) | **0,689 (0,671)** | **0,693 (0,687)** | 0,558 (0,542) |
| Sécheresse (SWI moyen, min, jours secs, très secs) | 0,706 (0,694) | 0,673 (0,659) | 0,587 (0,530) |
| Excès d'eau (drainage, ruissellement, jours saturés) | 0,626 (0,589) | 0,668 (0,658) | 0,658 (0,626) |
| Bilan (pluie − ETP, ETP) | 0,599 (0,584) | 0,620 (0,625) | 0,437 (0,429) |
| Eau complète | 0,693 (0,663) | 0,660 (0,671) | 0,496 (0,495) |
| Chaleur + pluie | 0,618 (0,596) | 0,661 (0,665) | 0,581 (0,569) |
| **Chaleur + eau simple** | 0,674 (0,649) | **0,695 (0,707)** | 0,572 (0,489) |
| Chaleur + eau complète | 0,681 (0,651) | 0,683 (0,692) | 0,515 (0,465) |
| Cycle entier : jours ≥ 32 °C, SWI moyen, jours secs | 0,553 (0,525) | 0,643 (0,637) | 0,560 (0,486) |

Forêt aléatoire, centré, validation année : eau complète 0,709 (long), 0,673 (non irrigué) ; chaleur + eau complète
0,711 et 0,707 ; chaleur seule 0,591 et 0,633 ; pluie seule 0,608 et 0,548. L'AUC groupée avec la cible brute monte
à 0,80-0,88 (non irrigué : eau complète 0,878, chaleur + eau simple 0,839), mais elle mélange l'effet de l'année :
on ne s'y fie pas.

**Comparaisons, régression, centré, validation année** (différence d'AUC moyenne par année ; intervalle à 95 %)

| A contre B | Long | Non irrigué | Irrigué |
|---|---|---|---|
| Eau simple contre pluie seule | **+0,079 (0,033 à 0,127)** | **+0,057 (0,007 à 0,106)** | −0,038 (−0,137 à 0,063) |
| Eau simple contre chaleur seule | **+0,114 (0,061 à 0,167)** | +0,046 (−0,009 à 0,104) | +0,083 (−0,034 à 0,207) |
| Chaleur + eau contre chaleur | **+0,100 (0,057 à 0,140)** | **+0,049 (0,019 à 0,080)** | +0,097 (0,008 à 0,190) |
| Chaleur + eau contre eau seule | −0,015 (−0,040 à 0,010) | +0,002 (−0,047 à 0,042) | +0,014 (−0,047 à 0,071) |
| Chaleur + eau contre chaleur + pluie | **+0,056 (0,012 à 0,096)** | **+0,035 (0,003 à 0,067)** | −0,009 (−0,109 à 0,101) |
| Sécheresse contre excès d'eau | **+0,080 (0,014 à 0,141)** | +0,005 (−0,045 à 0,049) | −0,071 (−0,162 à 0,017) |
| Eau complète contre eau simple | +0,004 (−0,030 à 0,038) | −0,034 (−0,073 à 0,002) | −0,062 (−0,214 à 0,071) |
| Par stade contre cycle entier (chaleur + eau) | **+0,121 (0,074 à 0,166)** | **+0,053 (0,023 à 0,083)** | +0,012 (−0,069 à 0,114) |

**Niveau national (corrélation de Spearman avec l'anomalie moyenne, 36 années)** : SWI moyen au remplissage
+0,69 ; jours secs au remplissage −0,70 ; SWI moyen à la floraison +0,55 ; jours secs à la floraison −0,39 ;
pluie à la floraison +0,68 ; bilan pluie − ETP sur le cycle +0,62 ; jours ≥ 32 °C à la floraison −0,60 ; drainage
sur le cycle +0,18 (aucun lien net). Sur le non irrigué (16 années) : SWI au remplissage +0,74, jours secs au
remplissage −0,74.

**Jours tolérés pour l'eau** (échantillon long, rapport des chances à année égale, cible perte relative).

| Variable | ≥ 1 jour | ≥ 5 | ≥ 10 | ≥ 20 |
|---|---|---|---|---|
| Jours de SWI < 0,2 à la floraison | 2,03 (perte 19 % contre 9 %) | 2,20 | 2,22 | **3,25** (14 années) |
| Jours de SWI < 0,4 à la floraison | 1,22 | 1,33 | 1,51 | 1,24 |
| Jours de SWI < 0,4 au remplissage | 1,11 | 1,35 | 1,38 | 1,31 |

Sur le non irrigué : SWI < 0,2 à la floraison : 1,37 pour ≥ 1 jour ; 1,39 pour ≥ 5 jours (11 années) ; SWI < 0,4 à
la floraison : 1,51 pour ≥ 10 jours. Effets plus faibles, échantillons petits.

**Poids standardisés** (régression sur échantillon centré, chaleur + eau simple, long) : jours ≥ 32 °C à la
floraison +0,28, au remplissage +0,15, en végétatif +0,09 ; SWI moyen en végétatif +0,86, à la floraison −1,27,
au remplissage −0,36. **Ne pas interpréter variable par variable** : les SWI des trois stades sont fortement
corrélés (signes opposés qui se compensent). On s'appuie sur les écarts d'AUC.

**Lecture.**
1. L'eau (humidité du sol) prédit nettement mieux que la pluie (+0,08) et que la chaleur seule (+0,11), entre
   départements d'une même année.
2. La chaleur n'ajoute rien à l'eau (−0,015 ; +0,002), alors que l'eau ajoute à la chaleur (+0,10 ; +0,05).
3. **Test de contrôle.** Le non irrigué est plus sensible à l'eau que l'irrigué (AUC 0,69 contre 0,56) et perd 30 %
   de ses cas contre 10 %. L'irrigation protège, l'eau pèse là où elle manque. Sur le non irrigué seul, l'avantage
   de l'eau sur la chaleur seule (+0,046) n'est pas significatif (intervalle −0,009 à 0,104), alors que l'ajout de
   l'eau à la chaleur l'est (+0,049). L'échantillon irrigué est peu informatif (pertes rares, 606 lignes, AUC proches
   du hasard même pour la chaleur seule : 0,475).
4. La sécheresse prédit mieux que l'excès d'eau sur l'échantillon long ; sur le non irrigué, on ne les sépare pas.
   Le drainage et le ruissellement n'apportent rien (eau complète contre eau simple : +0,004 ; −0,034).
5. Le calage par stade bat le cycle entier : +0,12 (long) et +0,05 (non irrigué) ; pas de différence sur l'irrigué.
6. Un sol très sec (SWI < 0,2) à la floraison double les chances de perte dès 1 jour. Le seuil SWI < 0,4 est faible.

**Limites.**
- **Chaleur et sécheresse sont liées**, et le SWI d'ISBA dépend déjà de la température et de l'ETP : ces essais ne
  séparent pas l'effet de l'eau de celui de la chaleur. On peut dire que l'eau domine la prédiction ici, pas que la
  chaleur n'a pas d'effet.
- Le SWI est une sortie de modèle (sol moyen du département), pas une mesure ; la moyenne départementale lisse les
  extrêmes.
- Échantillon non irrigué : 16 années, intervalles larges. Les séries Agreste « irrigué » et « non irrigué »
  n'ont pas été recalées sur Schauberger.
- Maïs seulement ; semis fixé au 20 avril ; pas de test sur une autre période (1959-1988).

## 9. Synthèse : ce qui est fixé, ce qui ne l'est pas (01/12/2026)

**Ce que les essais indiquent (maïs, à confirmer sur le blé).**

| Question | Réponse des essais | Solidité |
|---|---|---|
| Règle par stade ou sur le cycle ? | Par stade : +0,05 à +0,12 d'AUC par année (§7, §8) | Nette avec la forêt, incertaine en régression pour le long |
| Jours ou degrés au-dessus du seuil ? | Jours : aucune différence mesurable (§6, §7) | Bonne, trois essais concordants |
| Un seuil ou plusieurs ? | Un seul : plusieurs surajustent (§6) ou ne changent rien (§7) | Bonne |
| Jours chauds tolérés à la floraison (Tx ≥ 32 °C, moyenne départementale) | 0 à 3 jours (§6, §7) | Bonne pour 1 à 3 jours ; plus de 5 jours : peu de données |
| Jours chauds tolérés au remplissage | 0 à 3 jours, effet plus faible à année égale (§7) | Moyenne |
| Poids chaleur contre eau | **Eau ≥ chaleur** : eau simple 0,69, chaleur seule 0,57 (§8) | Nette sur le long, non significative sur le non irrigué seul |
| Quelle variable d'eau ? | Humidité du sol (SWI) par stade ; pas de drainage ni de ruissellement | Bonne ; SWI très sec (< 0,2) plus parlant que < 0,4 |
| Excès d'eau ? | Négligeable à cette échelle (§8) | Moyenne |
| Gel ? | Pas de lien national net (−0,19) ; peu testé | Faible |
| Pouvoir de prédiction | Entre départements d'une même année : 0,6 à 0,7. Groupé avec l'année : 0,77-0,80 | Le score reste **indicatif** |

**Ce qui n'est pas fixé (à décider ensemble).**
1. **Forme de la règle** (deux niveaux, indice continu 0-1 à la Le Roux, autre) : décision du 01/12/2026, aucune
   forme conservée d'avance (§4, point 1). Les essais ne comparent pas encore les formes : ils ne testent que
   « perte ≥ 10 % » contre des comptages de jours. **Comparées au §11 : les formes ne se distinguent pas en précision.**
2. **Cible du calage** : perte (≥ 10 % sous la tendance) ou anomalie continue. Tout ce qui précède utilise la perte.
3. **Seuil du jour** : fourchette propagée jusqu'au verdict, ou valeur centrale.
4. **Période de calibration** : 1990-2025, ou aller chercher SIM2 1959-1990.
5. **Poids de chaque famille** : l'eau ne doit pas peser moins que la chaleur ; les valeurs précises ne sont pas
   séparables (limite du §8).
6. **Ambition affichée** : score indicatif, et sort du colza (calage seulement si l'AUC dépasse 0,58-0,60).
7. **Semis** : fenêtres calculées sur un semis fixe au 20 avril ; le calage ne valide pas l'effet d'un décalage.
8. **Autres cultures** : blé, tournesol, colza non testés.

**Prochaines étapes possibles.** (a) Comparer des formes de règle (deux niveaux, indice continu 0-1) sur les mêmes
rendements. (b) Tester une cible continue. (c) Refaire avec le blé. (d) Tester un semis adapté à la région.
(e) Mettre à jour le référentiel candidat (étape 4 du §3) seulement après décision.

## 10. Journal des essais : méthode, paramètres, précautions

**Données**
- Rendements : Schauberger et al. (1990-2018, t/ha × 10 = q/ha, noms de départements convertis en codes), Agreste
  2019-2025 ; 23 départements d'Agreste recalés sur la définition de Schauberger (161 lignes `AGRESTE_RECALE`).
  Échantillons non irrigué / irrigué : Agreste 2010-2025 (`MAIS_GRAIN_NON_IRRIGUE`, `MAIS_GRAIN_IRRIGUE`).
- Climat : SIM2 quotidien, moyenne des mailles des communes du département (pondérée par le nombre de communes) ;
  température (`climat_departement_quotidien.parquet`) et eau (`eau_departement_quotidien.parquet`).
- Stades : degrés-jours du maïs (formule min-max, base 6 °C, plafond 30 °C) depuis un semis fixé au 20 avril :
  levée 85, début de floraison 780, fin 1080, maturité 1 800 (valeurs de ce calcul ; `CALENDRIERS` est passé à 80 et
  1 850 le 04/12/2026, non rejoué) ; fenêtres SOL (semis-levée), VEG, FLO, REM, CYC
  (levée-maturité) ; cycle coupé au 31 octobre (20 % des cycles n'atteignent pas la maturité).

**Cibles**
- Perte : rendement ≥ 10 % sous la tendance du département (polynôme de degré 2 sur 1990-2025 pour l'échantillon
  long ; droite pour l'Agreste sur 16 ans). Surface médiane ≥ 3 000 ha (long) ou ≥ 1 000 ha (Agreste), ≥ 20 ou
  ≥ 12 années.
- Perte relative (§7, §8) : anomalie ≥ 10 points sous la moyenne des départements de l'année.

**Modèles et validation**
- Régression logistique avec pénalité L2 (C = 0,3), variante L1 (C = 0,1, §6 seulement), forêt aléatoire (300
  arbres, 15 observations minimum par feuille), variables standardisées pour la régression.
- Validation hors échantillon : une année laissée de côté ; ou un bloc de 6 groupes géographiques de départements
  (K-moyennes sur les centres des communes) laissé de côté.
- Intervalles : rééchantillonnage des années (300 tirages au §6, 2 000 aux §7 et §8) sur la différence d'AUC.
- Rapports des chances à année égale : Mantel-Haenszel, une table 2 × 2 par année.
- Seuils d'humidité du sol (SWI) : 0,4 (sec), 0,2 (très sec), 0,9 (saturé).

**Ce qui a changé de lecture en route**
- §6 annonçait 0,77-0,80 d'AUC. Après contrôle de l'année (§7), la mesure comparable est 0,62 : le 0,77 mélangeait
  l'effet de l'année.
- §6 concluait « chaleur seule contre pluie seule : indiscernables ». Confirmé en §7, puis expliqué en §8 : la pluie
  est un mauvais indicateur de l'eau, le SWI fait nettement mieux.
- L'idée du cumul de degrés (au lieu des jours) ne s'est confirmée à aucune étape pour le maïs.
- « Chaleur seule » du §8 (3 variables de jours chauds) vaut 0,57 sur le long ; « par stade » du §7 (avec pluie et
  gel) vaut 0,62 : les deux ne se comparent qu'entre jeux de même composition.

**Reproduire** (depuis `Depot/sae301-flora-data`, avec `FLORA_DATA_DIR=F:/flora-data` et scikit-learn disponible ;
passer `--lib` si installé à part)
1. `python -m flora_data.outils.preparer_calage` (rendements et climat de température) ;
2. `python -m flora_data.outils.preparer_calage_eau` (eau, environ 1 min 30) ;
3. `python -m flora_data.outils.explorer_calage_mais` (§6, environ 10 min) ;
4. `python -m flora_data.outils.explorer_calage_mais_annee` (§7, environ 5 min) ;
5. `python -m flora_data.outils.explorer_calage_mais_eau` (§8, environ 8 min).

Sorties : `reference/calage/calage_mais_*.csv` et `.parquet`, `eau_departement_quotidien.parquet`.
Outils ajoutés et non commités : `preparer_calage_eau.py`, `explorer_calage_mais_annee.py`,
`explorer_calage_mais_eau.py` (scikit-learn n'est pas dans les dépendances).

## 11. Étape 3 : forme de la règle, comparée sur les rendements (01/12/2026, exploratoire)

**Question.** Le contrat laisse la forme ouverte (§4, point 1). On compare quatre façons de tirer un score des mêmes
règles, calées sur les rendements. Cible : perte relative (§7), AUC moyenne par année ; calibration faite sur les
années d'entraînement seulement (année ou bloc laissé de côté). Outil : `explorer_calage_mais_regle.py`.

| Forme | Principe | Source de la forme |
|---|---|---|
| **tolérance** | nombre de règles dépassées ; chaque règle a un nombre de jours tolérés calé sur les rendements (critère : vrais positifs − faux positifs moyen par année) | Schauberger et al. 2021 (jours tolérés calés sur les rendements) ; seuils courts de Le Roux et al. 2024 |
| **indice** | moyenne d'indices continus de 0 à 1, un par règle (sigmoïde ajustée sur les rendements) | Le Roux et al. 2024 (normalisation 0-1 par fonction de réponse) ; les coefficients sont ajustés ici, alors que Le Roux les tire de la littérature |
| **hybride** | verdict de la tolérance, puis indice pour départager | proposition de l'analyse (Claude, non validée par le groupe) (combine les deux sources) |
| **régression** | régression logistique sur les variables centrées, poids appris | référence des §7 et §8 (Schauberger 2021 pour la méthode) |

Variables des règles : chaleur = jours ≥ 32 °C à la montée en végétation (VEG), floraison (FLO) et remplissage (REM) ;
eau = jours de SWI < 0,2 (« eau jours »), ou niveau de SWI moyen par stade (« eau niveau »).

**AUC moyenne par année, validation année laissée de côté** (entre parenthèses : bloc)

| Échantillon et jeu | tolérance | indice | hybride | régression |
|---|---|---|---|---|
| Long, chaleur | 0,572 (0,551) | 0,569 (0,531) | 0,575 (0,533) | 0,574 (0,550) |
| Long, chaleur + eau jours | 0,607 (0,598) | 0,601 (0,559) | 0,611 (0,585) | 0,608 (0,600) |
| Long, chaleur + eau niveau | 0,614 (0,591) | 0,604 (0,530) | 0,608 (0,574) | **0,652** (0,637) |
| Non irrigué, chaleur | 0,635 (0,643) | 0,650 (0,625) | 0,651 (0,634) | 0,647 (0,624) |
| Non irrigué, chaleur + eau jours | 0,616 (0,637) | 0,647 (0,618) | 0,634 (0,643) | 0,650 (0,633) |
| Non irrigué, chaleur + eau niveau | 0,627 (0,631) | 0,663 (0,605) | 0,646 (0,624) | **0,696** (0,706) |

**Comparaisons** (différence d'AUC par année ; intervalle à 95 % ; validation année)

- **Avec des variables en jours** (chaleur, chaleur + eau jours) : aucune différence mesurable entre les quatre
  formes. Hybride contre tolérance : +0,003 à +0,018 (intervalles autour de zéro) ; hybride contre indice :
  −0,014 à +0,010 ; tolérance contre régression : de −0,034 à −0,001.
- **Avec le niveau de SWI** : la régression (poids appris) fait mieux que les règles à poids égaux : +0,044 sur le
  long (−0,009 à +0,095, non significatif), **+0,050 sur le non irrigué (0,002 à 0,105)** contre l'hybride, et
  +0,069 (0,004 à 0,138) contre la tolérance.
- Au sein des règles à poids égaux, **tolérance, indice et hybride ne se distinguent pas** (écarts de ±0,01 à
  ±0,03, intervalles qui contiennent zéro).

**Jours tolérés calés, stables d'un pli à l'autre** (« tolérés » = on dépasse la tolérance au-delà de ce nombre)

| Règle | Long | Non irrigué |
|---|---|---|
| Chaleur à la floraison (Tx ≥ 32 °C) | 1 jour (tous les plis) | 1 jour (tous les plis) |
| Chaleur au remplissage | 2 jours (tous les plis) | 1 à 2 jours |
| Chaleur en végétatif | 3 jours | 3 jours |
| SWI < 0,2 à la floraison | 0 jour | 0 à 8 jours (instable) |
| SWI < 0,2 au remplissage | 3 à 20 jours (instable) | 2 à 20 jours (instable) |
| SWI < 0,2 en végétatif | 0 à 3 jours | 0 à 12 jours (instable) |

Les tolérances de chaleur sont stables et courtes (1 à 3 jours) : elles confirment les §6 et §7 et se rapprochent
de Le Roux (2 à 5 jours, blé). Celles de l'eau en jours de SWI très sec ne sont **pas stables** : il vaut mieux
utiliser le niveau de SWI que des jours tolérés pour l'eau.

**Verdict « à risque » (règle de tolérance, année laissée de côté, jeu chaleur + eau jours, échantillon long)**

| Règles dépassées | Part signalée | Perte si signalé | Perte sinon | Sensibilité | Spécificité | Rapport des chances à année égale |
|---|---|---|---|---|---|---|
| au moins 1 | 55 % | 14,1 % | 6,8 % | 71 % | 47 % | 2,2 |
| au moins 2 | 30 % | 18,4 % | 7,6 % | 50 % | 73 % | 2,7 |

Chaleur seule, au moins 2 règles : 13 % signalés, perte 23,8 % contre 8,9 %, spécificité 89 %, sensibilité 28 %.
Sur le non irrigué, chaleur seule, au moins 2 règles : perte 37,7 % contre 16,1 %, rapport des chances 4,4 (13
années).

**Lecture.**
1. **La forme de la règle ne change pas la qualité de la prédiction** tant que les variables sont des jours :
   les quatre formes donnent la même AUC (0,57 à 0,65), aux marges d'erreur près. Ce choix doit donc se faire sur
   la lisibilité et le coût de mise en œuvre, pas sur la précision.
2. **Les poids comptent plus que la forme.** Quand l'eau est donnée par un niveau (SWI moyen), des poids appris
   gagnent 0,04 à 0,07 d'AUC sur des poids égaux. Les poids égaux de Le Roux (tous les risques pèsent pareil) ne sont
   pas la bonne hypothèse pour le maïs ici.
3. **Le verdict reste faible.** Même le meilleur seuil de verdict signale la moitié des cas pour doubler le risque.
   Un verdict « à risque » est un signal d'attention, pas une prédiction de perte (cohérent avec l'AUC de 0,6 à 0,7).
4. **Pas de forme continue nécessaire pour le verdict.** Le gain de l'indice continu pour départager n'est pas mesurable.

**Limites.** Poids égaux dans les règles de tolérance et d'indice (seule la régression les apprend) ; une seule
culture ; la cible est la perte relative ; seuils de SWI (0,2) fixés pendant l'analyse, sans source ni validation du groupe (voir §12) ; les tolérances d'eau sont
instables et ne doivent pas servir telles quelles.

## 12. Sources de chaque choix : ce qui vient de la littérature, ce qui est un choix de l'analyse (non validé)

Règle de lecture : **« Source »** = un document que nous avons lu (voir §2 pour ce qui a été lu et ce qui ne l'a pas
été). **« Choix de l'analyse »** = pas de source : décidé par Claude pendant les essais, **pas validé par le groupe FA2** ; le groupe doit le valider ou le changer, et le dire dans le rapport au lieu de
le présenter comme établi. Les références complètes (titres, DOI) sont à compléter dans la bibliographie du
rapport ; seuls le jeu de rendements (doi 10.5880/PIK.2021.001) et les revues citées au §2 sont vérifiés ici.

| Choix dans nos essais | D'où il vient | Réserve |
|---|---|---|
| Cible : perte = rendement ≥ 10 % sous la tendance du département | **Source** : Schauberger et al. 2021, *Agric. For. Meteorol.* | Leur tendance est un lissage LOESS ; la nôtre est un polynôme de degré 2 (**choix de l'analyse**, approximation). Ben-Ari et al. 2018 (*Nat. Commun.* 9, 1627) : **article lu** (§13.2), précédent sur le blé en France (loess, −10 %) |
| Perte relative (10 points sous la moyenne de l'année) | **Choix de l'analyse**, dans l'esprit des effets fixes d'année de Schlenker et Roberts 2009 (résumés lus seulement) et du « choc » relatif de Zhu et al. 2021 | À présenter comme notre contrôle, pas comme une méthode de la littérature |
| Seuil de chaleur du maïs : 32 °C | **Source** : Hawkins et al. 2013, *Glob. Change Biol.* (seuil optimal 32 °C pour compter les jours) | Lu : résumé et ajustement du seuil. Nos essais ont aussi testé 30, 34 et 36 °C (§6) |
| Nombre de jours, pas degrés cumulés | **Source** : Hawkins et al. 2013 (comptage meilleur) ; contrepoids Schlenker et Roberts 2009 | **Confirmé par nos essais** (§6, §7) |
| Jours tolérés = chances de perte au moins doublées | **Source** : méthode de Schauberger et al. 2021 | Nos valeurs (0 à 3 jours) se comparent à Le Roux et al. 2024 (2 à 5 jours) et sont **loin des 23 jours de notre référentiel candidat** |
| Comparaison par stade et sur le cycle entier | **Source** : Le Roux et al. 2024 (phases) ; Magno et al. 2022 (colza, par stade : R² 13,4 % contre 9,2 %, sans test hors échantillon) | Schauberger travaille au mois, pas au stade |
| Stades en degrés-jours : levée 80, floraison 780-1080, maturité 1 850 (85 et 1 800 avant le 04/12/2026) | **Source** : Lorgeou (ARVALIS), Perspectives Agricoles n° 309, 2005 (levée 80, floraison 790-1070, maturité 1 600-2 100), milieux de fourchette (`CALENDRIERS`) | Formule min-max, base 6 °C, plafond 30 °C : formule de la chambre d'agriculture de Normandie et d'ARVALIS, **identique à notre fonction** (§13.3, vérification par résumé) |
| Semis fixe au 20 avril | **Choix de l'analyse** (simplification) | Les semis sont plus précoces dans le Sud (Caubel et al. 2015, 2018 : **textes non lus**, seulement les résumés). Fenêtres décalées (§6) |
| Eau par l'humidité du sol (SWI) | **Choix de l'analyse**, motivé par Zhu et al. 2021 (les modèles de culture ratent l'excès d'eau) | Le Roux 2024 utilise un bilan (pluie − ETP) : nous l'avons testé, il prédit moins bien (§8). SWI = sortie du modèle ISBA de Météo-France |
| Seuils de SWI : 0,4 (sec), 0,2 (très sec), 0,9 (saturé) | **0,4 : proche du seuil FAO-56 (0,45) ; 0,2 et 0,9 : choix de l'analyse, sans source (voir §13.1)** | À présenter comme tels ; une étude de sensibilité (autres seuils) reste à faire, ou une source météorologique à trouver |
| Forêt aléatoire en comparaison | **Source** : Schauberger et al. 2021 (a aussi utilisé des forêts) et Zhu et al. 2021 (forêt aléatoire + SHAP) | Schauberger signale le surapprentissage d'une forêt sur ses propres données : nous ne la validons que hors échantillon |
| Validation : une année laissée de côté | **Source** : Schauberger et al. 2021 | Zhu : validation à 5 plis, non vérifiée sur la séparation des années |
| Validation : bloc de départements laissé de côté | **Choix de l'analyse** (6 blocs de K-moyennes) | Évite qu'un département voisin « fuie » dans l'entraînement |
| Régression L2 (C = 0,3), forêt (300 arbres, 15 par feuille) | **Choix de l'analyse**, non ajustés (pas de réglage fin) | À dire : valeurs raisonnables, non optimisées |
| Rapport des chances à année égale (Mantel-Haenszel) | **Source** : méthode statistique classique (Mantel et Haenszel, 1959, *J. Natl. Cancer Inst.*) | Référence à vérifier au moment de la bibliographie |
| Intervalles par rééchantillonnage des années | **Choix de l'analyse** (bootstrap standard) | 36 années : intervalles larges |
| Sensibilité non stationnaire (périodes 1990-2004 et 2005-2025) | **Source** : Ceglar et al. 2020, *Environ. Res. Lett.* | Découpe en deux périodes : choix de l'analyse |
| Poids de la pluie en baisse, irrigation | **Source** : Hawkins et al. 2013 | Notre test irrigué contre non irrigué (§8) le confirme dans la même direction |
| Ordres de grandeur de pertes par stade (floraison, remplissage) | **Source** : Waqas et al. 2021, *Plants* (revue, tableau 2) | Valeurs hétérogènes, utilisées comme contrôle d'ordre de grandeur seulement |
| Seuils en fourchettes et non en valeur unique | **Source** : Aubry et al. 2025, *Eur. J. Agron.* | Pas encore appliqué dans le calage (§4, point 3) |
| Rendements | **Source** : Schauberger et al. 2022 (doi 10.5880/PIK.2021.001, CC BY 4.0) puis Agreste (SAA, 2010-2025) | 23 départements d'Agreste recalés sur Schauberger : choix de l'analyse (§5) |
| Climat | **Source** : Météo-France, SAFRAN-ISBA SIM2 quotidien (data.gouv.fr) | Moyenne par département : lisse les extrêmes (§6) |

**Comment on l'écrit dans le rapport.** Pour chaque seuil ou paramètre : « fixé d'après [source] » ou « choix du groupe, voir justification » (seulement une fois validé par le groupe ; sinon « choix provisoire de l'analyse »).
Aucune valeur ne doit rester sans l'un des deux. Mise à jour du 01/12/2026 (§13) : le seuil de SWI sec a
une source (FAO-56), la base et le plafond des degrés-jours aussi, Ben-Ari a été lu. **Restent sans source : les
seuils de SWI très sec (0,2) et saturé (0,9)**, et le seuil de stress hydrique du maïs de Laurent (valeur non publiée).

## 13. Sources vérifiées : recherche du 01/12/2026

Recherche faite pour remplacer les « choix de l'analyse » du §12 par des sources. Chaque ligne dit **comment** la
source a été vérifiée : **texte lu** (passage lu dans le document), **partiel** (une partie seulement),
**résumé** (aperçu de recherche, texte non lu : à relire avant de citer un chiffre). Les références sont données
telles que les pages les affichent ; DOI et pages à recontrôler au moment de la bibliographie finale.

### 13.1 Humidité du sol (SWI) : définition et seuil de stress

| Élément | Source | Vérification |
|---|---|---|
| **Définition du SWI d'ISBA** : SWI = (w_tot − w_wilt) / (w_fc − w_wilt), avec w_tot l'humidité volumétrique de la colonne de sol simulée, w_fc la capacité au champ et w_wilt le point de flétrissement. SWI = 0 au point de flétrissement, 1 à la capacité au champ. | Vidal J.-P., Martin E., Franchistéguy L., Habets F., Soubeyroux J.-M., Blanchard M., Baillon M. (2010), « Multilevel and multiscale drought reanalysis over France with the Safran-Isba-Modcou hydrometeorological suite », *Hydrol. Earth Syst. Sci.* 14, 459-478, doi:10.5194/hess-14-459-2010, éq. (1) | **Texte lu** (PDF). L'article cite la validation du SWI d'ISBA contre des mesures de terrain (Habets et al. 1999 ; Paris Anguela et al. 2008 ; Rüdiger et al. 2009) : sous-estimation limitée même pendant l'été 2003 (SMOSREX, Sud-Ouest) |
| **Seuil de stress hydrique du maïs grain** : la plante réduit sa transpiration quand l'eau facilement utilisable est épuisée. Fraction d'épuisement p = **0,55** (maïs grain, ETc ≈ 5 mm/jour), donc stress quand il reste moins de **1 − p = 0,45** de l'eau disponible, c'est-à-dire **SWI < 0,45** si le SWI d'ISBA joue le rôle de « eau disponible restante / eau disponible totale ». Correction : p = p_table + 0,04 (5 − ETc), bornée à [0,1 ; 0,8] ; p est 10 à 25 % plus bas par temps chaud et sec ; ±5 à 10 % selon le sol (argileux plus bas, sableux plus haut). Maïs doux : p = 0,50. | Allen R.G., Pereira L.S., Raes D., Smith M. (1998), *Crop evapotranspiration, guidelines for computing crop water requirements*, FAO Irrigation and Drainage Paper 56, Rome, chapitre 8, tableau 22 | **Texte lu** (page FAO, tableau 22 et équations 82-83). La conversion « 1 − p » est notre dérivation (le chapitre donne la déplétion, pas un seuil de SWI) ; elle suppose que SWI d'ISBA ≈ eau disponible relative de la colonne, ce qui est la définition de Vidal |
| **Classes de sécheresse du sol (SSWI)** : événement de sécheresse locale si l'indice standardisé est inférieur à **−0,84** (probabilité 20 % dans la loi normale) ; seuil plus extrême **−1,64** (5 %). Distribution : lissage par noyau gaussien de l'empirique, sur 50 ans, par mois de l'année. | Vidal et al. 2010 (même article, §2.2 et §2.3.1), qui reprend McKee et al. 1993 et suit Andreadis et al. 2005 et Wang et al. 2009 | **Texte lu** |
| Aucun seuil officiel de Météo-France sur le SWI (0,4 ou autre) | Recherche dans les rapports CatNat et sur data.gouv.fr : Météo-France traite la sécheresse géotechnique par périodes de retour, pas par seuil de SWI. Un forum data.gouv rappelle que le SWI ne caractérise pas le niveau de sécheresse en un lieu | **Résumé** ; le document `doc_swi_catnat_277.pdf` renvoie une page introuvable |

**Conséquence pour nos seuils (§8).** Notre seuil « sec » de SWI < 0,4 se rapproche du seuil FAO-56 de **0,45** :
on adopte 0,45 avec sa source. Nos seuils « très sec » (0,2) et « saturé » (0,9) **n'ont toujours pas de
source** : à remplacer par le seuil SSWI de Vidal (−0,84, puis −1,64), disponible dans SIM2 (colonne `SSWI_10J`,
non encore extraite), ou à tester en sensibilité.

**Limite à dire.** Une communication de Laurent, Ullmann et Castel (2024, AIC Paris, pp. 110-111, texte lu :
2 pages) compare, pour le maïs en Pays de la Loire, un indice tiré du SWI brut et un indice de stress hydrique
issu d'un **bilan hydrique à deux réservoirs propre à la culture** (Jacquart et Choisnel 1995, *La Météorologie*
8, 29-44, doi:10.4267/2042/51939) : corrélation avec le ratio sinistres/primes de l'assurance climatique **0,096 pour
le SWI**, **0,72 pour le bilan propre au maïs**. Un seuil de stress par culture y est défini, mais **sa valeur n'est
pas donnée** (travail « in preparation ») ; la thèse complète (Université de Bourgogne, 2024, Biogéosciences,
directeurs A. Ullmann et T. Castel) n'a pas pu être lue (serveur indisponible). Lecture : le SWI est un indicateur
d'eau correct mais **pas le meilleur** ; un bilan hydrique propre au maïs (phénologie, réserve utile) peut faire
mieux. C'est la suite logique (voir 13.4).

### 13.2 Chaleur et cible

| Élément | Source | Vérification |
|---|---|---|
| Seuil de 32 °C et comptage de jours | Hawkins E., Fricker T.E., Challinor A.J., Ferro C.A.T., Ho C.K., Osborne T.M. (2013), « Increasing influence of heat stress on French maize yields from the 1960s to the 2030s », *Glob. Change Biol.* 19(3), 937-947, doi:10.1111/gcb.12069 | **Texte partiel** (méthodes et début des résultats). Fait confirmé : Tmax de juin-août, **moyenne nationale** pondérée par la surface de maïs ; 32 °C « choix optimal pour un simple comptage de jours » ; l'indicateur de « degrés-jours » est optimal à 26,5 °C mais s'ajuste moins bien. **Rendements nationaux FAOSTAT 1961-2010, climat E-OBS 0,5°**. Limites reconnues : indicateur saisonnier, pas de dates de semis, pas de rendements régionaux. Le coefficient par jour chaud n'est pas dans la partie lue |
| Perte ≥ 10 % sous la tendance, tendance par régression locale (loess) | Ben-Ari T., Boé J., Ciais P., Lecerf R., Van der Velde M., Makowski D. (2018), « Causes and implications of the unforeseen 2016 extreme yield loss in the breadbasket of France », *Nat. Commun.* 9, 1627, doi:10.1038/s41467-018-04087-x | **Texte lu** (méthodes et résultats). Perte sévère < −10 %, extrême < −15 % ; −10 % ≈ un écart-type ≈ 10e centile. Rendements Agreste du blé tendre, 27 départements, 1958-2016, climat SAFRAN agrégé au département. Régressions logit, sélection par BIC, validation sur 2016 laissée de côté. **Pas d'AUC** dans le texte ; données de rendement « sur demande » à l'auteur, **pas de code publié** |
| Même cible et mêmes jours tolérés calés sur les rendements | Schauberger et al. (2021), voir §2 | Texte lu (§2) |
| Seuil de chaleur du maïs aux États-Unis : 29 °C ; Afrique : 30 °C | Schlenker W., Roberts M.J. (2009), *PNAS* 106 : maïs 29 °C ; Lobell D.B. et al. (2011), *Nature Climate Change* 1, 42-45 : au-dessus de 30 °C, −1 % de rendement par degré-jour (−1,7 % en sécheresse) | **Résumé** seulement : pour comparaison d'ordre de grandeur, pas pour fixer nos seuils |

**Nuance importante pour Hawkins.** Hawkins compte les jours chauds sur **tout l'été** et en **moyenne
nationale**. Nos règles comptent les jours **par stade** et **par département** : elles prolongent sa méthode,
elles ne la répliquent pas. Il faut le dire dans le rapport.

### 13.3 Phénologie et degrés-jours du maïs

| Élément | Source | Vérification |
|---|---|---|
| Formule des degrés-jours du maïs : (Tmin + min(Tmax ; 30)) / 2 − 6, soit **base 6 °C, plafond 30 °C** | Chambre d'agriculture de Normandie, document « NTK variétés maïs fourrage » ; ARVALIS (modèle de prévision du stade 32 % de matière sèche en base 6-30 °C) | **Résumé** (snippet de recherche). Notre fonction `degres_jours` (formule « min_max ») applique exactement la même expression (`explorer_jours_toleres.py`). À recontrôler dans le document avant citation |
| Sommes de températures de référence (levée 80-85, floraison 790-1 070, maturité 1 600-2 100 en base 6-30) | ARVALIS (milieux de fourchette, `CALENDRIERS`, §12) | Déjà dans le dépôt ; à citer avec le titre exact du document ARVALIS |
| La base 6 n'est pas la seule possible | Étude INRA/ARVALIS sur les seuils statistiques de températures (semis-levée : 8 et 2 °C ; levée-floraison : 9 et 7 °C), notice « Seuil optimal des sommes de température, application au maïs (*Zea mays* L.) » (AGRIS) | **Résumé** : auteurs et année à retrouver |

### 13.4 Ce que ça change pour les essais (réalisé au §14 : voir les résultats)

1. **Seuil « sec » du SWI : 0,45 au lieu de 0,4** (FAO-56, maïs grain). Étude de sensibilité à faire (0,40 / 0,45 / 0,50).
2. **Seuils « très sec » et « saturé » : à remplacer** par le SSWI de Vidal (−0,84 et −1,64), à extraire de SIM2
   (`SSWI_10J`), ou à abandonner (le saturé n'a rien apporté, §8).
3. **Bilan hydrique propre au maïs** (FAO-56 : p = 0,55, coefficient cultural du maïs, réserve utile du sol ; ou
   modèle à deux réservoirs de Jacquart et Choisnel) : à tester face au SWI, car la seule étude trouvée qui
   compare les deux (Laurent 2024) donne 0,72 contre 0,10 en faveur du bilan propre à la culture. Les réserves
   utiles par commune sont déjà dans le dépôt (`reference/sol/reserve_utile_commune.csv`, rasters `AWCr_mm_0_200`).
4. **Réécrire §6 et §12** : la méthode de Hawkins est saisonnière et nationale, pas par stade ; Ben-Ari est un
   précédent sur le blé en France (loess, −10 %), pas sur le maïs.

### 13.5 Jeux de données et modèles déjà agrégés, trouvés

| Ressource | Contenu | Utilisable ? |
|---|---|---|
| **Schauberger et al.** (déjà utilisé) : rendements départementaux 1900-2018, doi 10.5880/PIK.2021.001, CC BY 4.0 | maïs, blé, tournesol, colza | **Oui**, déjà dans `brut/rendements_schauberger/` |
| **Agreste (SAA)** (déjà utilisé) : 2010-2025, maïs irrigué et non irrigué | rendements et surfaces | **Oui** |
| **SIM / SAFRAN-ISBA-MODCOU** (Météo-France, data.gouv.fr « Météo-France : données SIM ») | SWI, ETP, SSWI (`SSWI_10J`), drainage, ruissellement | **Oui**, déjà dans `brut/safran/` ; SSWI à extraire |
| **FAO-56** | p par culture, formule de correction | **Oui** (section 13.1) |
| **Ben-Ari et al. 2018** | modèles logit « probabilité de perte » sur le blé, 27 départements | Méthode comparable ; données seulement sur demande |
| Nóia-Júnior et al. 2025, *Field Crops Research* (blé, départements, 1980-2019, indices climatiques et maladies, forêt aléatoire) | blé seulement | À lire si on traite le blé (**non lu**) |
| Étude de simulations régionales de cultures, événements extrêmes France (maïs, blé ; 2003, 2007) : le modèle rate l'excès d'eau | modèle de culture | **Titre exact et auteurs à retrouver** (**non lu**) |
| Laurent et al. (2024) | indice de stress hydrique du maïs et sinistralité Groupama | Données d'assurance non publiques |
| INSEE / Agreste 2026 (campagne maïs très touchée par canicules et sécheresse) | actualité | Contexte, pas une donnée de calage |

Aucun jeu public de « pertes de rendement déjà agrégées avec indicateurs climatiques par stade » n'a été trouvé :
nos indicateurs par stade sont donc faits maison, à partir de sources publiques (rendements Schauberger et
Agreste, climat SIM).

## 14. Étape 4 : bilan hydrique FAO-56 du maïs contre humidité du sol, seuils sourcés (01/12/2026, exploratoire)

**Pourquoi.** Le §13 a trouvé une source pour chaque seuil d'eau (FAO-56 pour le SWI sec, Vidal 2010 pour le SSWI) et
un indice (Laurent 2024) où un bilan hydrique propre au maïs corrèle bien mieux que le SWI brut avec les sinistres
d'assurance (0,72 contre 0,096). On teste ici si cela se retrouve sur nos rendements. Outil :
`explorer_calage_mais_fao.py`. Même évaluation que le §8 (perte relative, AUC moyenne par année, année ou bloc laissé
de côté, trois échantillons : long, non irrigué, irrigué).

**Bilan hydrique implémenté** (coefficient cultural unique, FAO-56 chapitres 6 et 8 ; Jacquart et Choisnel 1995 pour
l'idée de bilan à réservoirs).
- ETc = Kc × ETP (ETP de SIM2). Kc suit les degrés-jours du maïs : initial jusqu'à la levée, croissance linéaire
  jusqu'au début de floraison, 1,20 en mi-saison (jusqu'à la fin de floraison), décroissance linéaire jusqu'à la
  maturité.
- TAW (eau totale disponible) = réserve utile du sol, moyenne du département (`reserve_utile_commune.csv`, médiane
  des départements : **90 mm**, 2 départements sans valeur remplacés par la médiane).
- p = 0,55 (tableau 22), corrigé chaque jour : p = 0,55 + 0,04 (5 − ETc), borné à [0,1 ; 0,8].
- Déplétion : Dr(t) = Dr(t−1) − (pluie − ruissellement) + ETa, bornée à [0, TAW] ; départ : Dr(0) = TAW × (1 − SWI du
  jour du semis). Coefficient de stress Ks = 1 si Dr ≤ p·TAW, sinon (TAW − Dr) / ((1 − p)·TAW) ; ETa = Ks × ETc.
- **Valeurs prises sans les avoir lues** : Kc initial = 0,30 (la valeur est une image illisible dans la page FAO
  consultée) et Kc fin = 0,60 (grain récolté humide ; le tableau donne aussi 0,35 pour du grain séché au champ).
  Kc mi-saison = 1,20 et la correction de p sont, elles, lues dans FAO-56.
- Pas d'irrigation dans le bilan (voir limites).

**Indicateurs par stade** : jours de stress (Ks < 1) ; déficit relatif 1 − ΣETa/ΣETc ; jours de SWI < 0,45
(1 − p, §13.1) ; jours de SSWI < −0,84 et < −1,64 (Vidal 2010, colonne `SSWI_10J` de SIM2 : 17 % des jours-départements
sont sous −0,84 et 2,4 % sous −1,64, contre 20 % et 5 % attendus).

**AUC moyenne par année, centré, validation année laissée de côté (régression ; entre parenthèses : bloc)**

| Jeu de variables | Long | Non irrigué | Irrigué |
|---|---|---|---|
| Chaleur seule | 0,574 (0,550) | 0,647 (0,624) | 0,475 (0,399) |
| SWI, seuil 0,4 (§8) | 0,689 (0,671) | 0,693 (0,687) | 0,558 (0,542) |
| **SWI, seuil 0,45 (FAO-56)** | **0,706 (0,687)** | 0,698 (0,696) | 0,482 (0,455) |
| SSWI (jours < −0,84 et < −1,64) | 0,673 (0,655) | 0,650 (0,633) | 0,577 (0,499) |
| Bilan FAO : jours de stress | 0,591 (0,562) | 0,448 (0,447) | 0,478 (0,406) |
| Bilan FAO : déficit relatif | 0,652 (0,648) | 0,646 (0,638) | 0,526 (0,456) |
| Bilan FAO : stress + déficit | 0,661 (0,650) | 0,670 (0,678) | 0,507 (0,443) |
| Chaleur + SWI 0,45 | 0,691 (0,664) | 0,698 (0,706) | 0,487 (0,417) |
| Chaleur + SSWI | 0,665 (0,647) | 0,695 (0,694) | 0,532 (0,464) |
| **Chaleur + bilan FAO (stress + déficit)** | 0,654 (0,634) | **0,702 (0,723)** | 0,482 (0,387) |

Forêt aléatoire, validation année : SWI 0,45 : 0,682 (long), 0,676 (non irrigué) ; bilan FAO 0,638 et 0,677 ;
chaleur + bilan FAO 0,642 et 0,708 ; chaleur + SWI 0,45 : 0,674 et 0,701.

**Comparaisons** (régression, différence d'AUC par année ; intervalle à 95 %)

| A contre B | Long | Non irrigué |
|---|---|---|
| Bilan FAO contre SWI 0,45 | −0,044 (−0,098 à 0,005) | −0,028 (−0,080 à 0,025) |
| Déficit relatif contre SWI 0,45 | −0,053 (−0,115 à 0,004) | −0,052 (−0,123 à 0,015) |
| **Jours de stress FAO contre SWI 0,45** | **−0,114 (−0,185 à −0,051)** | **−0,251 (−0,342 à −0,159)** |
| SSWI contre SWI 0,45 | −0,032 (−0,085 à 0,024) | −0,048 (−0,129 à 0,026) |
| **SWI 0,45 contre SWI 0,4** | **+0,017 (0,002 à 0,034)** | +0,005 (−0,010 à 0,021) |
| Bilan FAO contre chaleur seule | **+0,087 (0,024 à 0,142)** | +0,023 (−0,046 à 0,095) |
| Chaleur + bilan FAO contre chaleur + SWI 0,45 | −0,036 (−0,085 à 0,007) | +0,004 (−0,033 à 0,045) |
| Chaleur + bilan FAO contre chaleur | **+0,080 (0,022 à 0,132)** | **+0,055 (0,011 à 0,102)** |
| Chaleur + SSWI contre chaleur + SWI 0,45 | −0,025 (−0,081 à 0,028) | −0,003 (−0,037 à 0,033) |

Sur l'échantillon irrigué, toutes les comparaisons ont des intervalles qui contiennent zéro (AUC proches du hasard).

**Niveau national (corrélation de Spearman avec l'anomalie moyenne ; 36 années, 16 pour le non irrigué)** : déficit
relatif du bilan FAO sur le cycle **−0,81** (long), **−0,84** (non irrigué) ; déficit en mm sur le cycle −0,81 ;
SWI moyen au remplissage +0,69 ; SSWI < −0,84 au remplissage (jours) −0,73 ; jours ≥ 32 °C à la floraison −0,60 ;
jours de stress FAO sur le cycle −0,57. **Le déficit relatif du bilan FAO est le meilleur indicateur de la
variabilité d'une année à l'autre** de tous ceux testés.

**Jours tolérés, nouveaux seuils sourcés** (rapport des chances à année égale, cible perte relative)

| Variable | Échantillon | ≥ 1 jour | ≥ 5 | ≥ 10 |
|---|---|---|---|---|
| **SSWI < −1,64 au remplissage** | long | **5,16** (perte 30,5 % contre 9,7 % ; 131 cas, 14 années) | 4,75 | 4,32 |
| SSWI < −1,64 au remplissage | non irrigué | 4,54 (35 % contre 19 %) | 4,19 | 3,86 |
| SSWI < −1,64 à la floraison | long | 2,47 (28 % contre 10 %) | 3,06 | 4,42 (32 cas, 7 années) |
| SSWI < −1,64 à la floraison | non irrigué | 1,47 | 1,91 | 3,42 (29 cas, 6 années) |
| SWI < 0,45 au remplissage | long | 1,98 (11,2 % contre 5,1 %) | 1,52 | 1,51 |
| SWI < 0,45 à la floraison | long | 1,07 | 1,15 | 1,24 |
| Jours de stress FAO à la floraison | long | 0,67 | 0,86 | 1,12 |

**Lecture.**
1. **Le bilan hydrique FAO-56 ne fait pas mieux que le SWI** sur nos rendements : il fait au mieux aussi bien (non
   irrigué) et tend à faire moins bien sur le long (−0,04, intervalle de −0,10 à +0,01). Laurent 2024 (0,72 contre
   0,096) ne se retrouve pas ici. Les deux études n'ont pas la même cible (sinistres d'assurance contre rendements
   départementaux), ni le même découpage.
2. **Les jours de stress FAO sont un mauvais indicateur chez nous** (−0,11 et −0,25) : avec une réserve utile médiane de
   90 mm, presque tous les départements-années ont au moins un jour de stress à la floraison (2 208 sur 2 356) : la
   variable ne distingue plus rien. Le **déficit relatif** (quantité de stress) vaut bien mieux que le **nombre de
   jours** de stress.
3. **Le bilan FAO décrit très bien l'année** (corrélation nationale −0,81) mais **pas mieux les écarts entre
   départements** d'une même année : c'est sur cette seconde mesure que se juge le score départemental.
4. **Seuil SWI sec : 0,45 (FAO-56) au lieu de 0,4** : légèrement meilleur sur le long (+0,017), neutre sur le non
   irrigué. On l'adopte, il a une source.
5. **Le SSWI < −1,64 (Vidal 2010) est le signal le plus fort** : rapport des chances de 4 à 5 au remplissage, sur les
   deux échantillons, pour 1 à 10 jours seulement. Il remplace avantageusement le seuil « très sec » SWI < 0,2 qui n'avait
   pas de source. Réserve : peu de cas (131, 14 années), donc des intervalles larges ; à reconfirmer avec le blé.
6. **Chaleur + eau fait mieux que la chaleur seule** (+0,08 long, +0,055 non irrigué) quelle que soit la façon de
   décrire l'eau (SWI, SSWI ou bilan) : la conclusion du §8 tient.

**Limites.**
- Le bilan hydrique est un modèle simplifié : coefficient cultural unique, sans irrigation, sans stades fins, moyennes
  départementales de ETP, pluie et réserve utile (les non-linéarités sont lissées).
- **La réserve utile (médiane 90 mm) paraît basse** pour un maïs qui enracine à 1 à 1,7 m (FAO-56) : si elle est sous-
  estimée, les jours de stress sont surestimés (c'est ce que l'on observe). La source de la réserve utile du dépôt
  (rasters AWC 0-200 cm, classes BDGSF) doit être vérifiée avant de conclure sur le bilan.
- Kc initial (0,30) et Kc fin (0,60) supposés, non lus ; la courbe de Kc est suivie en degrés-jours et non en jours.
- Le SSWI de SIM2 (`SSWI_10J`) est calculé par Météo-France sur 10 jours ; **sa période de référence n'a pas été
  vérifiée**. Vidal 2010 définit les seuils −0,84 et −1,64 pour des SSWI à pas de temps de 1 à 24 mois : les appliquer à
  un SSWI de 10 jours est une extension de notre part. Un SSWI < −1,64 est rare par construction (5 % attendus),
  donc peu de cas au stade floraison.

**Ce que cela change pour la règle (§11).** Pour l'eau, garder des **niveaux** (SWI moyen par stade, seuil sec 0,45)
plus **un seuil de sécheresse intense sourcé** (SSWI < −1,64, Vidal 2010), plutôt que des jours de stress du bilan FAO.
Le bilan propre au maïs n'apporte rien de plus à l'échelle départementale tant que la réserve utile n'est pas
vérifiée ; il reste utile pour décrire l'année (déficit relatif).

> **Avertissement (03/12/2026, audit).** Les §1 à §14 ont été calculés avec le fichier Schauberger `FILTERED` et une
> tendance ajustée avec l'année évaluée. Le maïs a été rejoué avec `RAW` et une tendance sans l'année évaluée
> (2 444 couples, 20,6 % de pertes, au lieu de 2 356 et 18,1 %) : les AUC du tableau du §6 (rejoué) bougent de moins de 0,03,
> mais **les chiffres détaillés des §6 à §8 et les scripts `explorer_calage_mais_eau.py`, `_fao.py`, `_annee.py` et
> `_regle.py` n'ont pas été rejoués** et gardent l'ancienne méthode. À lire comme des ordres de grandeur.
> Le §7 montre aussi que l'AUC du maïs perd environ 0,15 une fois l'effet année retiré : la comparaison avec le blé
> (§15) ne vaut qu'à méthode égale, c'est-à-dire en AUC groupée (maïs 0,73 à 0,79, blé 0,45 à 0,62) ; en AUC par
> année, le blé est de 0,45 à 0,59.

## 15. Blé tendre d'hiver : calage (03/12/2026, refait deux fois après audit)

Outil : `explorer_calage_ble.py`. Données sourcées : rendements Schauberger et al. (1990-2018, fichier **RAW**),
Agreste (2019-2025), climat SAFRAN par département, calendrier du blé de `CALENDRIERS`. **71 départements, 2 485 couples
département × année, campagnes 1991-2025, 15,2 % de pertes** (rendement au moins 10 % sous la tendance du
département). Semis supposé fixe au 20 octobre.

**Corrections faites après les deux audits indépendants du 03/12.**
1. **Biais de survie des rendements.** Le fichier `FILTERED` de Schauberger retire des valeurs extrêmes qui sont
   réelles : 127 couples blé en 1991-2018, dont 41 en 2016 et 18 en 2003, les pires années. Le fichier `RAW`
   coïncide avec Agreste (834 couples en commun, rapport médian 1,000, corrélation 0,999). On utilise donc `RAW`
   (`preparer_calage.py`), pour le blé **et** le maïs. 2016 compte 71 départements, 65 % de pertes, anomalie
   médiane -25 %. Les 5 trous restants avant 2019 sont comblés par Agreste.
2. **Fuite d'information.** La tendance quadratique de chaque département est ajustée **sans l'année évaluée**
   (blé et maïs, même méthode).
3. **Incertitude.** L'AUC par année est calculée avec un intervalle à 95 % par rééchantillonnage des années.

| Jeu de variables | AUC, année laissée de côté | AUC par année (moyenne) | AUC, bloc de départements |
|---|---|---|---|
| Tout le cycle | 0,55 à 0,57 | 0,54 à 0,59 | 0,60 à 0,63 |
| Par stade, standard (8 var.) | 0,54 à 0,56 | 0,52 à 0,56 | 0,60 à 0,68 |
| Par stade, 40 variables | 0,54 à 0,62 | 0,50 à 0,57 | 0,64 à 0,73 |
| Gel seul | 0,53 à 0,57 | 0,46 à 0,52 | 0,60 à 0,62 |
| Chaleur seule | 0,45 à 0,49 | 0,45 à 0,51 | 0,53 à 0,57 |
| Pluie seule | 0,52 à 0,57 | 0,54 à 0,57 | 0,59 à 0,66 |

Les 18 intervalles à 95 % de l'AUC (année laissée de côté, demi-largeur de 0,11 à 0,16 selon le jeu) **contiennent tous 0,5**. Le maïs, avec la
même méthode : 0,73 à 0,79 (année laissée de côté) et 0,74 à 0,81 (bloc de départements) ; avant correction, 0,73 à
0,78 : la comparaison avec le maïs tient.

**Lecture prudente.**
- Le résultat est **non concluant** : le signal ne se distingue pas du hasard. Il n'y a qu'environ 35 campagnes
  indépendantes, et quelques années très mauvaises portent la majorité des pertes, ce qui rend l'AUC fragile.
- La **chaleur** n'améliore rien (AUC sous ou autour de 0,5). Il ne faut pas en conclure qu'elle est sans effet : le
  calage département × année ne la voit pas.
- Le **gel de montaison** : au moins 1 jour à -2 °C, 170 cas, 22,4 % de pertes contre 14,7 % (rapport de chances
  1,7). **Mais** 2,7 sur 1991-2005 et 1,2 seulement sur 2006-2025, et l'AUC par année du modèle « gel seul » est de
  0,46 à 0,52 : le signal vient d'une année à l'autre, il est confondu avec l'effet année. Au moins 1 jour à -4 °C :
  9 cas sur 4 années (1993, 2016, 2021, 2022). Résultats **descriptifs seulement**.
- Limites : semis fixe au 20 octobre partout, climat moyenné sur le département, stades en degrés-jours sans
  vernalisation, maladies et verse non vus. **Fuite résiduelle faible** : les étiquettes des années d'entraînement
  utilisent une tendance qui contient l'année test, et le filtre de surface utilise toutes les années. La littérature
  (Schauberger et al.) trouve des AUC plus élevées avec d'autres variables : l'écart peut venir de nos choix.

**Conséquence.** Pour le blé, garder les seuils de la littérature (ARVALIS, Gate et al.), **ne pas dire qu'ils sont
calés**, et présenter le score comme **indicatif**. Pistes : semis par région, effet année en modèle mixte, indicateur
de stress hydrique (SWI), cible continue.
