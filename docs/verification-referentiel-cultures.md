# Vérification du référentiel de cultures

FLORA2050 (SAÉ 3.01, groupe FA2). Du pôle DEV au pôle DATA, le 30/11/2026.
Fichier examiné : `referentielCultures_sae301_FA2.xlsx` (rendu J1), **40 cultures**. Il n'a pas été modifié.

## En bref

- Le référentiel donne **une valeur par culture**. Le moteur a besoin de valeurs **par stade** (degrés-jours de
  chaque stade, seuils de gel et de chaleur par stade, nombre de jours tolérés).
- Pour les quatre cultures vérifiées, **cinq valeurs sont à corriger ou à préciser en priorité** (§1).
- Plusieurs sources citées n'ont pas pu être ouvertes. « Non vérifié » ne veut pas dire « faux ».

## 1. À corriger ou préciser en priorité

| Culture | Valeur actuelle | Constat | Proposition |
|---|---|---|---|
| Maïs grain (et fourrage) | stress thermique 30 °C | Inférieur à l'optimum maximal indiqué (33 °C). Sur le climat observé de Seine-et-Marne, `Tx > 30` survient à **tous les cycles** (8,4 jours) | 36 °C à la floraison, 38 °C pour un stress grave (relevé J1, ARVALIS) |
| Blé tendre | gel -4 °C | Vrai **à partir du stade épi 1 cm**. Appliqué à tout le cycle, il se déclenche dans **91 % des cycles** | -4 °C d'épi 1 cm à la fin de la montaison ; autres valeurs avant et après (§3) |
| Colza | gel -10 °C | La source citée donne -10 °C comme niveau de dégâts possibles aux stades avancés ; résistance vers **-15 °C**, seuil létal vers **-18 °C** | distinguer ces stades |
| Tournesol | gel -10 °C | Relevé J1 : -10 °C vaut pour la plante au repos (ECOCROP) ; jeune plante entre 0 et -5 °C selon la source. Non revérifié ce jour | à trancher par stade |
| Orge | hiver -4 °C, printemps -10 °C | Ordre probablement **inversé** : l'orge de printemps est plus exposée au gel que l'orge d'hiver (ARVALIS, repris par la presse agricole ; résumé de recherche, pages non ouvertes) | vérifier les deux lignes |

## 2. Les quatre cultures, valeur par valeur

✅ source lue ce jour · 🟢 concorde avec le relevé sourcé du J1 (non rouvert) · 🟠 à préciser · 🔴 à corriger ·
⚪ aucune source lisible trouvée

### Blé tendre d'hiver

| Donnée | Valeur | Avis | Détail |
|---|---|---|---|
| Température de base | 0 °C | ✅ | ARVALIS, « base 0°C » (semis → épi 1 cm) |
| Degrés-jours à maturité | 2800 | 🟢 | Chambres d'agriculture Pays de la Loire et Bretagne : « grain pâteux », base 0 **écrêtée à 25 °C** (plafond absent du fichier). Source unique |
| Gel | -4 °C | 🟠 ✅ | ARVALIS : « en dessous de -4°C à -5°C » à partir d'épi 1 cm |
| Eau | 550 mm | 🟢 | FAO : 450 à 650 mm |
| Optimum | 15-20 °C | ⚪ | |
| Stress thermique | 25 °C | 🟢 | `Tx > 25` au remplissage (plusieurs sources au J1). La page ARVALIS rouverte ce jour cite 25 °C sans le fixer comme seuil |

### Maïs grain

| Donnée | Valeur | Avis | Détail |
|---|---|---|---|
| Température de base | 6 °C | ✅ | ARVALIS : sommes « en base 6-30° » : **plafond 30 °C** à ajouter |
| Degrés-jours à maturité | 1800 | 🟠 🟢 | De 1600 à 2100 selon la précocité (grain à 32 % d'humidité) : **choisir un groupe** |
| Gel | 0 °C | 🟢 | De la levée à 8-10 feuilles, et en fin de cycle. Source unique |
| Eau | 650 mm | 🟢 | FAO : 500 à 800 mm |
| Optimum | 18-33 °C | ⚪ | |
| Stress thermique | 30 °C | 🔴 | voir §1 |

### Colza d'hiver

| Donnée | Valeur | Avis | Détail |
|---|---|---|---|
| Température de base | 0 °C | ✅ | SEMAE |
| Degrés-jours | 2330 | 🟠 ✅ | La source dit « cycle végétatif », pas semis → récolte. Sur le climat observé, 2330 est atteint vers le **18 mai** (semis 25 août) ; au 5 juillet le cumul est d'environ **3140** |
| Gel | -10 °C | 🔴 ✅ | voir §1 (Terre-net / Terres Inovia) |
| Eau, optimum, stress thermique | 550 mm, 15-25 °C, 38 °C | ⚪ | Le seul optimum trouvé (3-7 °C) concerne la vernalisation |

### Tournesol

| Donnée | Valeur | Avis | Détail |
|---|---|---|---|
| Base et degrés-jours | 4,8 °C et 1810 | ✅ | Académie d'Agriculture : base 4,8, 1780 (précoces) et 1840 (mi-précoces) ; 1810 en est la moyenne. L'autre couple publié (base 6, 1570, Terres Inovia, relevé J1) est cohérent aussi : **ne jamais mélanger les deux** |
| Gel | -10 °C | 🔴 | voir §1 |
| Eau | 800 mm | 🟠 | Relevé J1 : FAO 600 à 1000 mm (tous climats) ; Académie d'Agriculture 400 mm (France) |
| Optimum | 18-25 °C | ⚪ | |
| Stress thermique | 28 °C | 🟠 | Relevé J1 : 33 °C à la floraison (Terres Inovia, source unique) |

## 3. Valeurs par stade déjà trouvées (base pour le moteur)

Tirées de `source_seuil-v1.csv` (J1, 215 lignes avec lien et extrait). **Aucune n'a de relecteur** (`verifie_par`
vide) : la base les refusera comme valeurs réelles tant qu'une personne ne les a pas relues.

**Blé tendre**, degrés-jours depuis le semis, base 0 écrêtée à 25 °C, une seule source (série cohérente) :
épi 1 cm 1100 · 2 nœuds 1300 · épiaison 2000 · grain pâteux 2800.
Autre repère (INRAE et ARVALIS) : maturité = épiaison + 780. ARVALIS : épi 1 cm entre 650 et 1250 selon variété et
date de semis.

| Stade (blé) | Seuil journalier | Statut au J1 |
|---|---|---|
| Avant endurcissement | gel `Tn` -6 °C | source unique, relue ce jour (ARVALIS) |
| Tallage, plante endurcie | -12 à -15 °C | contradictoire selon les sources |
| Épi 1 cm à montaison | -4 °C | vérifiée |
| Dernière feuille pointante | -2 °C | source unique |
| Floraison | 0 °C | source unique |
| Méiose, fécondation | chaleur `Tx` 30 à 32 °C | source unique |
| Remplissage | chaleur `Tx` 25 °C | vérifiée |

**Maïs grain**, base 6, plafond 30 : levée 80 à 90 · floraison femelle 790 à 1070 · maturité 1600 à 2100.
Gel 0 °C (levée à 8-10 feuilles) ; chaleur 36 °C à la floraison, 38 °C grave. La page INRAE SICLIMA calcule les
stades avec la température **moyenne** : la formule des degrés-jours doit être celle de la source des cumuls.

## 3 bis. Seuils de gel par phase extraits par le pipeline (blé)

`extraire_stics` lit les 11 fichiers de variétés françaises de blé d'hiver du modèle STICS (Gawinowski et al., INRAE
et Arvalis, <https://doi.org/10.57745/FDPIXY>, Licence Ouverte 2.0). Sortie : `reference/referentiel/`, avec la
traçabilité attendue par la base (`methode_obtention = FICHIER_MODELE`, **`verifie_par` vide**). Les quatre gels par
phase sont activés et identiques d'une variété à l'autre.

| Phase (libellé du fichier) | `tgel…10` | `tgel…90` | Repère ARVALIS (§3) | Cycles franchissant le seuil 10 %, Seine-et-Marne |
|---|---|---|---|---|
| Levée (`plantlet or emergence frost`) | -4 °C | -20 °C | | 6,2 % |
| Juvénile, jusqu'à AMF | -10 °C | -20 °C | -12 à -15 endurci ; -6 non endurci | 24,4 % |
| Adulte | -4,5 °C | -10 °C | -4 à la montaison | 0,0 % |
| Floraison et après | -4,5 °C | -6,5 °C | **0 °C : désaccord** | 0,0 % |

Pour comparaison, -4 °C appliqué à tout le cycle est franchi dans **90,6 %** des cycles.

- Sens des paramètres : **confirmé**, voir la section suivante.
- Test : SAFRAN 1991-2020, semis 25/10. Bornes des phases en degrés-jours simples, d'une autre source (§3), avec
  une levée à 150 supposée. Une maille de 8 km sous-estime le gel dans les bas-fonds.
- Chaleur : le fichier active `tmaxremp` = **38 °C**, la température au-delà de laquelle le remplissage du grain
  **s'arrête** : ce n'est pas le début du stress, que le référentiel place à 25 °C.
- **Les cumuls de développement de STICS ne se recopient pas dans `dj_passage`** : ils sont freinés par la
  vernalisation et la photopériode. Recopiés tels quels, ils placent la maturité vers le 24 mai.
- Maïs, colza et tournesol : voir ci-dessous.

### Sens des paramètres, vérifié dans la documentation officielle (30/11/2026)

Sources : Beaudoin et al., *STICS soil-crop model*, Quae 2023 (doi:10.35690/978-2-7592-3679-4, accès libre,
CC BY-NC-ND 4.0 ; copie dans `brut/modeles/stics_doc/`), §4.4.4, et le dictionnaire des paramètres `inputs.csv`
livré avec le modèle (dépôt SticsRPacks).

| Paramètre | Définition | Ce que le dégât touche |
|---|---|---|
| `tgellev10` / `90` | température causant 10 % / 90 % de dégâts de gel | la **densité de plantes** (plantule) |
| `tgeljuv10` / `90` | idem | le **feuillage** (sénescence), jusqu'au stade AMF |
| `tgelveg10` / `90` | idem | le **feuillage**, après AMF |
| `tgelflo10` / `90` | idem | le **nombre de fruits** (grains) |
| `tdebgel`, `tletale` | début d'action du gel ; **température létale** | la plante |
| `tmaxremp` | température au-delà de laquelle le remplissage s'arrête | température **maximale de la plante** |
| `codetemp` | cumul des températures : 1 = air, 2 = plante | |

Conséquences :

- Le gel se juge sur la **température minimale de la plante**. La méthode empirique du modèle la prend égale à la
  température minimale de l'air (la méthode par bilan d'énergie, non) : nos tests correspondent à la première. La
  température maximale de la plante, elle, n'est jamais inférieure à celle de l'air : compter `Tx` de l'air
  sous-estime les arrêts de remplissage.
- **Correction d'une proposition précédente** : le seuil `90` ne veut pas dire que la culture meurt. Sur le feuillage,
  90 % de dégâts ne sont pas la mort ; seule `tletale` (-25 °C pour le blé) l'est.
- Les stades des fichiers plante correspondent à l'échelle BBCH : levée 09, AMF **35**, LAX 55, floraison 65, début de
  remplissage 71, maturité 89. AMF n'est donc pas exactement « épi 1 cm » (BBCH 30), approximation utilisée dans nos
  tests.
- Le livre publie les paramètres du **blé et du maïs** (tableaux du chapitre 15) : seuils de gel, `tdmin`, `tdmax`,
  `tmaxremp` et premiers cumuls concordent avec nos fichiers. Écart relevé : `tcxstop` du blé, 100 dans le livre,
  35 dans le jeu de variétés. Pour le maïs, le livre désactive le gel et donne `tmaxremp` = 40 : la ligne `corn` est
  ainsi confirmée par une source primaire, pas la ligne `maisopti`. Colza et tournesol n'y figurent pas.

## 3 ter. Maïs, colza, tournesol : fichiers STICS et recherches par stade

### Fichiers STICS (V10.0)

**Mise à jour du 01/12/2026** : la distribution officielle `JavaSTICS-10.5.0-STICS-10.5.0.zip` a été obtenue
(extraite dans `brut/modeles/stics_officiel/`). Ses fichiers `corn`, `rapeseed` et `proto_sunflower` sont
**identiques, au MD5 près,** aux copies SticsRPacks utilisées jusque-là : les valeurs ci-dessous sont inchangées,
leur source est désormais primaire (`source_type = PRIMAIRE`). Le tournesol reste un **prototype**, même dans la
distribution. `maisopti` n'y figure pas : il reste `SECONDAIRE` (données d'exemple). Licence : le modèle STICS est
sous **CeCILL-C v2.1** (équivalent français d'une LGPL ; doc 10.5.0, IDDN.FR.001.360007.000.S.C.2021.000.10000) ;
aucune mention propre aux fichiers plante n'a été trouvée. Le livre, lui, est sous CC BY-NC-ND 4.0 : on peut citer
ses tableaux, pas les rediffuser modifiés. **Confirmé par le livre (tableaux 15.x, 01/12/2026)** : maïs `corn`
(`tdebgel` 0, `tletale` -5, `tmaxremp` 40, gel de levée désactivé) et blé (seuils de gel par phase, `tdebgel` -4,
`tletale` -25). **Non couverts par le livre : colza et tournesol** (seulement vernalisation, racines, résidus) ;
à relire contre la littérature, notamment `tletale` du colza (-19 dans le fichier, Terres Inovia : mort vers -18).
`maisopti` n'est pas confirmé. `verifie_par` reste vide : la base
refusera ces lignes comme valeurs réelles tant qu'une personne ne les a pas relues. Les prototypes `orge d'hiver` et
`pois` de la distribution portent des valeurs de gel qui ressemblent à un gabarit (levée -20, floraison -4,5, comme
le blé) : non extraits.

Historique : les fichiers avaient d'abord été copiés des dépôts publics SticsRPacks (`SticsRTests`, `data`), faute
d'accès à la distribution (inscription sur la forge INRAE). Gel (`10` / `90`), °C ; « désactivé » = le modèle ne
l'utilise pas.

| Phase | Colza | Tournesol | Maïs (`corn`) | Maïs (`maisopti`) |
|---|---|---|---|---|
| Levée | -4 / -10 | -1 / -4 | désactivé | désactivé (-1 / -4) |
| Juvénile | -13 / -16 | -1 / -4 | désactivé | désactivé (-1 / -4) |
| Adulte | -13 / -19 | -1 / -4 | désactivé | désactivé (-1 / -4) |
| Floraison et après | -4,5 / -6,5 | désactivé | désactivé | désactivé (0 / -1) |
| Base de température | 0 | 4,8 | 6 | 6 |
| Chaleur au remplissage | désactivée | désactivée | 40 | 33,6 |

Test sur SAFRAN 1991-2020, avec les cumuls médians des variétés et une levée supposée à 85 degrés-jours :

| | Seine-et-Marne | Haute-Garonne | Nord |
|---|---|---|---|
| Maïs `corn`, maturité | 10/10 (atteinte 91 %) | 13/09 (88 %) | 27/10 (65 %) |
| Maïs `maisopti`, maturité | 20/10 (84 %) | 18/09 (87 %) | 01/11 (49 %) |
| Tournesol, maturité | 27/08 (100 %) | 16/08 (95 %) | 07/09 (100 %) |

Ces dates sont vraisemblables. Pour le colza, les cumuls dépendent de la vernalisation et de la photopériode : ils ne
sont pas utilisables tels quels.

### Valeurs par stade relevées dans la littérature

`docs/referentiel/valeurs_par_stade_sourcees.csv` : une ligne par valeur, avec **citation, organisme, titre, adresse,
date et type de source**. Aucune n'est relue (`verifie_par` vide).

### Désaccords à trancher

| Sujet | Les sources disent |
|---|---|
| Gel du colza, fleurs | STICS -4,5 / -6,5 ; APASEC : avortement « théoriquement » dès 0 °C |
| Gel du colza, plante en hiver | **concordant** : STICS -13 à -19 ; Terres Inovia résistance vers -15, mort vers -18 ; semis -4 (STICS et Yara) |
| Gel du tournesol en végétation | STICS (prototype) -1 / -4 ; AgroParisTech : résiste jusqu'à -7 à -8 |
| Chaleur du maïs | ARVALIS 36 à la floraison, 38 grave ; STICS au remplissage 40 ou 33,6 ; référentiel 30 |
| Optimum du maïs | ARVALIS 28-30 dans un article, 25-30 dans un autre |
| Base du tournesol | 4,8 (INRAE, Académie : 1780 à 1840 depuis le semis) ou 6 (cours : 1600 à 1700) : **ne pas mélanger** |

### Toujours introuvable dans les pages lues

Seuil chiffré de gel du maïs par stade ; degrés-jours du maïs grain par précocité (publiés en images) ; chaleur du
colza et du tournesol à la floraison (hors indicateur du modèle SUNFLO) ; degrés-jours du colza par stade ;
**nombre de jours tolérés par stade**, pour toutes les cultures ; seuils de sécheresse chiffrés par stade (presque
aucun). Non consultés : Terres Inovia (accès automatisé refusé), article OCL sur SUNFLO (refusé), document OPERA
(erreur 503).

## 3 quater. Combien de jours de stress par stade ? Exploration sur le passé (30/11/2026)

Outil `explorer_jours_toleres`, sorties `reference/referentiel/exploration_jours_*.csv`. Climat SAFRAN, stades en
degrés-jours (dates de semis et bornes : `CALENDRIERS` dans l'outil), départements cultivant réellement la culture
(72 pour le blé, 68 pour le maïs, 45 pour le tournesol). **Ce sont des constats pour guider DATA, pas des valeurs de
référentiel.**

### Ce qui est « normal » (cycles de 1991-2020)

| Règle | Médiane | 3 cycles sur 4 sous | 9 sur 10 sous |
|---|---|---|---|
| Blé, jours `Tx > 25` de l'épiaison à la maturité | 14 | 19 | 23 |
| Blé, jours `Tx ≥ 30` à la fécondation | 0 | 0 | 1 |
| Blé, jours `Tn ≤ -4` d'épi 1 cm à l'épiaison | 0 | 0 | 0 |
| Maïs, jours `Tx ≥ 36` à la floraison | 0 | 0 | 0 |
| Maïs, jours `Tx ≥ 36` de la levée à la maturité | 0 | 0 | 1 |
| Tournesol, jours `Tmoy > 28` de la floraison à la maturité | 0 | 0 | 2 |

L'exemple du contrat, « 4 jours d'échaudage tolérés » à plus de 25 °C, serait dépassé par plus de la moitié des cycles
de la période de référence.

### Les rendements en gardent-ils la trace ? (Agreste 2010-2025, tendance retirée par département)

Seuil choisi sur 2010-2017, rejoué sur 2018-2025. « Effet » : écart de rendement, en %, du côté défavorable du seuil
par rapport à l'autre.

| Règle (côté défavorable) | Seuil | Effet 2010-2017 | Effet 2018-2025 | Toutes années, à année égale |
|---|---|---|---|---|
| Maïs, chaleur à la floraison (au-dessus) | 0,1 j | -10,1 | -13,6 | -3,2 |
| Maïs, chaleur sur le cycle (au-dessus) | 0,3 j | -5,9 | -12,8 | -1,9 |
| Maïs, pluie à la floraison (en dessous) | 23,7 mm | -16,2 | -15,6 | -4,5 |
| Maïs, pluie sur le cycle (en dessous) | 263,5 mm | -7,1 | -12,1 | -2,7 |
| Tournesol, chaleur au remplissage (au-dessus) | 0,9 j | -7,6 | -11,0 | -1,6 |
| Tournesol, pluie à la floraison (en dessous) | 7,8 mm | -14,5 | -4,8 (24 cas) | -2,3 |
| Tournesol, pluie sur le cycle (en dessous) | 214,3 mm | -3,2 | -6,5 | -1,6 |
| **Blé, les cinq règles** | | | non concluant | |

Lecture :

- Pour le maïs et le tournesol, le **sens** de l'effet tient quand on retire une année. Mais comparés **la même
  année** entre départements, les écarts tombent à 1,6 à 4,5 points : une grande partie vient des mauvaises années
  communes (2019 et 2022 pour la chaleur).
- Les seuils sont des **moyennes départementales** : « 0,1 jour » ne se recopie pas dans `seuil_stade`, qui compte
  des jours en un point.
- Pour le blé, plus de chaleur accompagne de **meilleurs** rendements et plus de pluie de moins bons : ces règles
  simples ne captent pas ce qui fait varier le rendement (l'excès d'eau et les maladies ne sont pas modélisés).
  Aucune valeur n'est défendable par cette méthode.
- Chaleur et sécheresse arrivent ensemble : leurs effets ne sont pas séparés. 8 années de calage et 8 de contrôle
  restent peu.

**Proposition DEV** : fixer `seuil_stade` à partir de ce qui est normal sur la référence (par exemple la valeur
dépassée par un cycle sur dix), l'afficher comme tel, et ne pas le présenter comme un seuil agronomique sourcé.

## 3 quinquies. Référentiel candidat, au format des tables (30/11/2026)

Outil `preparer_referentiel`, sorties dans `reference/referentiel/candidat/` :
`referentiel_candidat.sql` (3 cultures, 11 stades, 11 règles) et `regles_candidates.csv` (source, désaccords,
suppositions). **Tout est `est_test = true`** : seuls le maïs (culture, stades, 3 règles), 5 règles du blé et 1 du tournesol sont relus (03/12/2026), rien ne doit être affiché comme sourcé. Les noms de
culture portent « (candidat) ».

Contrôlé : syntaxe PostgreSQL, colonnes, champs obligatoires et longueurs contre `01_schema.sql`. **Non chargé dans
une base** : les contraintes `CHECK` restent à vérifier par un chargement.

| Culture | Stade | Règle | Un jour compte si | Jours « normaux » (9 cycles sur 10) | Sources |
|---|---|---|---|---|---|
| Blé | Semis à épi 1 cm | GEL (relue le 03/12/2026) | `Tn ≤ -10` | 3 | désaccord |
| Blé | Semis à épi 1 cm | GEL_LETAL (éliminatoire, relue le 03/12/2026) | `Tn ≤ -25` | 0 | une seule |
| Blé | Épi 1 cm à 2 nœuds | GEL_MONTAISON (relue le 03/12/2026) | `Tn ≤ -4` | 0 | concordantes |
| Blé | 2 nœuds à épiaison | GEL_MONTAISON (relue le 03/12/2026) | `Tn ≤ -4` | 0 | une seule |
| Blé | Épiaison à grain pâteux | GEL_FLORAISON (relue le 03/12/2026) | `Tn ≤ -4,5` | 0 | désaccord |
| Blé | Épiaison à grain pâteux | ECHAUDAGE | `Tx > 25` | 23 | concordantes |
| Maïs | Levée à début floraison | GEL (relue le 03/12/2026) | `Tn ≤ 0` | 0 | une seule |
| Maïs | Floraison | CHALEUR_FLORAISON (relue le 03/12/2026) | `Tx ≥ 36` | 0 | concordantes |
| Maïs | Remplissage | ARRET_REMPLISSAGE (relue le 03/12/2026) | `Tx > 40` | 0 | désaccord |
| Tournesol | Levée à floraison | GEL | `Tn ≤ -1` | 0 | désaccord |
| Tournesol | Floraison à maturité | CHALEUR (relue le 03/12/2026, secondaire) | `Tmoy > 28` | 2 | une seule |

À savoir avant de s'en servir :

- **`seuil_stade` est calculé, pas sourcé** : c'est la valeur dépassée par un cycle sur dix en 1991-2020.
- Supposé : durées maximales de cycle, milieux de fourchettes pour le maïs et le tournesol, levée du tournesol,
  fenêtre de floraison du maïs. Les plages de semis viennent du relevé J1.
- Le stade de remplissage du maïs n'est mené à son terme que dans 71 % des cycles (210 jours, 68 départements), avec
  80 / 700 / 300 / 770 degrés-jours (Lorgeou 2005, 03/12/2026) ; c'était 78 % avec 85 / 695 / 300 / 720. `CALENDRIERS`
  (`explorer_jours_toleres.py`) est aligné sur 80 et 1850 depuis le 04/12/2026, mais les résultats du plan de calage
  et des scripts maïs secondaires (calculés avec 85 et 1800) n'ont pas été rejoués.
- Absents : colza (aucun cumul simple), règles de pluie (aucun seuil sourcé), profils de score.

### Deux défauts du contrat révélés par cet exercice

1. **`seuil_stade = 0`** : avec la formule de la note §5.1 (`OK` si `e < -m_risque`), un stade **sans aucun jour** de
   stress est classé `RISQUE`, car `e = 0`. Contournement utilisé : `seuil_stade = 0,5` avec marges absolues.
2. **Degrés-jours du maïs** : la source utilise `(Tmin + min(Tmax, 30)) / 2 - 6`. `methode_dj` ne propose que
   `SIMPLE` ou `PLAFOND`, calculés sur la température moyenne, et vaut pour toutes les cultures à la fois.

## 4. Ce qui manque pour calculer un verdict

1. **Le nombre de jours tolérés par stade** (`seuil_stade`) : aucun des fichiers examinés ne le donne. Un seuil
   journalier seul ne suffit pas : `Tx > 25` au remplissage du blé survient **14,6 jours par cycle** en
   Seine-et-Marne sur le climat observé, là où le blé est cultivé.
2. Les plages de semis, la durée maximale de cycle et le type de variété.
3. Un relecteur et une date pour chaque ligne.

## 5. Test sur le climat observé

SAFRAN, campagnes 1991-2020, moyenne sur les points rattachés aux communes. Dates de semis choisies pour le test.
Date médiane d'atteinte du cumul :

| Culture et valeurs | Seine-et-Marne | Haute-Garonne | Nord |
|---|---|---|---|
| Blé, 2800 (semis 15/10) | 27/07 | 09/07 | 02/08 |
| Blé, 1620 + 780 | 06/07 | 20/06 | 11/07 |
| Maïs, 1800 (semis 20/04) | 02/10 (atteint 96 %) | 09/09 (90 %) | 18/10 (76 %) |
| Tournesol, 4,8 et 1810 (semis 10/04) | 11/09 | 27/08 | 25/09 |
| Tournesol, 6 et 1570 | 06/09 | 22/08 | 19/09 |
| Colza, 2330 (semis 25/08) | 18/05 | 23/04 | 24/05 |

Blé, maïs et tournesol donnent des dates vraisemblables ; le colza non. Ce test contrôle l'ordre de grandeur, il ne
prouve pas la justesse d'une valeur.

## 6. Les 36 autres cultures : contrôles de cohérence seulement

- **23 cultures sur 40** ont toutes leurs valeurs ; il manque le stress thermique pour 13, les degrés-jours pour 8,
  la température de base et le besoin en eau pour 5, le gel pour 4.
- Optimum minimal égal au maximal : luzerne, pois protéagineux, petit pois.
- Stress thermique égal à l'optimum maximal : tomate, ray-grass.
- Une source réduite à une page d'accueil : petit épeautre, millet, amidonnier, lupin, miscanthus.
- Les sources sont données **par culture**, pas par valeur : on ne sait pas quel lien justifie quel chiffre.
- 33 cultures citent Recocrop / ECOCROP, des plages génériques mondiales.

## 7. Sources non lisibles ce jour

Document OPERA des chambres d'agriculture (erreur 503, cité par 9 cultures), pages FAO archivées sur
web.archive.org (17 cultures), site Terres Inovia (refus), Pleinchamp (maintenance), deux PDF de chambres
d'agriculture (introuvables).

## Pages lues pour cette vérification

- <https://www.arvalis.fr/infos-techniques/ble-tendre-le-stade-epi-1-cm-approche>
- <https://www.arvalis.fr/infos-techniques/lendurcissement-determine-la-tolerance-au-gel-des-cereales>
- <https://www.arvalis.fr/infos-techniques/quelles-consequences-des-temperatures-elevees-sur-le-remplissage-des-grains>
- <https://www.arvalis.fr/infos-techniques/mais-grain-quelles-varietes-choisir-pour-les-prochains-semis>
- <https://agroclim.inrae.fr/siclima/help/references/modeles_phenologiques.html>
- <https://www.semae-pedagogie.org/sujet/implantation-et-developpement/>
- <https://www.terre-net.fr/terres-inovia/article/135713/fortes-gelees-faire-un-bilan-a-la-parcelle-pour-le-colza>
- <https://www.agri-mutuel.com/wp-content/uploads/2023/06/FINAL-01.02.Q06-Tournesol.pdf>

## Gel du blé : pages ARVALIS retrouvées (04/12/2026)

Pages lues par Claude le 04/12/2026 (adresses tirées du relevé J1). Elles complètent les notes des règles de gel du blé,
sans changer aucune valeur.

| Page | Adresse | Citation |
|---|---|---|
| L'endurcissement détermine la tolérance au gel des céréales (08/02/2018) | https://www.arvalis.fr/infos-techniques/lendurcissement-determine-la-tolerance-au-gel-des-cereales | « Quand les plantes ne sont pas endurcies, […] des dégâts peuvent apparaître […] de - 6°C » ; « seuils de résistance maximale au froid […] - 12°C pour les variétés les moins résistantes et - 32°C, voire moins, pour les variétés les plus résistantes » ; levée : « ne dépasse pas - 8°C dans le meilleur des cas » |
| Froid sur céréales : faut-il craindre des dégâts ? (02/05/2024) | https://www.arvalis.fr/infos-techniques/froid-sur-cereales-faut-il-craindre-des-degats | « à tallage : résistance la plus forte à des températures < -12 à -15°C » ; « lors de la montaison : de -5 / -7°C à épi 1 cm, à progressivement 0°C vers floraison » ; « des températures à -1°C/0°C n'ont pas provoqué de dégâts, surtout lorsqu'elles étaient associées à de bons rayonnements » |
| Froid courant montaison : quels risques pour les céréales à paille ? (25/04/2024) | https://www.arvalis.fr/infos-techniques/froid-courant-montaison-risques-pour-cereales-paille | « si les températures sous abri passent en-dessous de -2°C environ pour des céréales autour du stade Dernière Feuille Pointante, il sera nécessaire d'observer les épis » |

Écarts avec la base, tranchés le 04/12/2026 (valeurs gardées, écart noté ; règle 3 à découper quand le cumul de la
dernière feuille pointante sera sourcé) :
- Règle 3 (2 nœuds à épiaison, -4) : ARVALIS donne une sensibilité croissante, -2 vers la dernière feuille pointante.
- Règle 4 (gel à la floraison, -4,5 selon STICS) : ARVALIS dit 0 vers la floraison, mais pas de dégâts observés à -1/0 avec un bon rayonnement.
- Le PDF AgriClim n'est plus à l'adresse du relevé J1 sur le site des Chambres des Pays de la Loire (404 le 04/12/2026), ni
  sur rd-pays-de-la-loire ou bretagne, ni dans l'archive web (seule une page 404 de 2024 y est gardée).

## Tournesol : moyennes de 89 variétés (04/12/2026)

Source principale remplacée par Casadebaig et al. (2017), arXiv 1701.00987, tableau 2 (relu par Lord le 04/12/2026) :
TDF1 765-907, moyenne 836 ; TDM3 1538-1831, moyenne 1673, depuis la levée, « observed on 89 cultivars phenotyped
since 2008 ». Floraison à maturité : 849 (milieu des bornes de Picheny) devient 837 (1673 - 836). `CALENDRIERS`
(maturité 1775 → 1763) suit ; les résultats d'exploration déjà calculés pour le tournesol n'ont pas été rejoués.
