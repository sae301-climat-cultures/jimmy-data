# Seuils de toutes les cultures (mis à jour le 17/12/2026)

Ce dossier contient deux documents, qui ont chacun leur rôle :

| Document | Rôle | Fichiers |
|---|---|---|
| **Agrégat de recherche** | **Pour le rendu.** Toutes les valeurs trouvées pendant la SAÉ (J1 et J2), **chacune avec sa source** : organisme, titre, URL, citation, date de consultation. C'est le fichier qu'on complète quand on trouve une nouvelle valeur | `seuils_toutes_cultures.xlsx` (onglets « A lire », « Tous les seuils », puis un par culture) et `seuils_toutes_cultures.csv` (496 lignes) |
| **Référentiel structuré** | **Ce qu'on utilise concrètement.** Tiré de l'agrégat par `outils/structurer_seuils.py`, avec des codes fermés et une ligne par valeur chiffrée. On ne le modifie jamais à la main | `referentiel/referentiel_seuils.xlsx`, et les CSV `seuils`, `sources`, `notes`, `listes` |

| Fichier du référentiel | Contenu |
|---|---|
| `referentiel/seuils.csv` | 414 seuils chiffrés et sourcés |
| `referentiel/sources.csv` | 169 documents, une ligne par document |
| `referentiel/notes.csv` | 82 informations sans seuil utilisable, à ne pas calculer |
| `referentiel/listes.csv` | Les valeurs permises de chaque colonne codée |
| `referentiel/seuils_retenus.csv` | **Le fichier d'import dans la base** : 246 seuils, une valeur retenue par seuil (voir « Une valeur par seuil ») |
| `referentiel/choix_seuils.csv` | Écrit à la main : pour chaque seuil trouvé dans plusieurs sources, la ligne retenue et pourquoi |

**Vérification.** Les 372 lignes d'origine ont été vérifiées par Lord le 11/12/2026 (`verifie_par`). Les 37 lignes ajoutées le même jour (`origine = J2-recherche-11-12`) sont marquées `À RELIRE` : elles doivent être relues avant de servir. Les 87 lignes ajoutées le 14/12/2026 (`origine = J2-recherche-14-12` : semis, durée du cycle, base, plafond et degrés-jours de l'orge, du colza, du soja, de la betterave et de la pomme de terre) sont aussi `À RELIRE`.

**Application.** Elle n'utilise aucun de ces fichiers directement. Les règles qu'elle applique sont dans `sae301-climat-cultures/sql/04_referentiel_candidat.sql` ; la colonne `utilise_application = oui` marque les 40 seuils qui en viennent.

## Une valeur par seuil (17/12/2026)

Un **seuil**, c'est une culture × un indicateur × une phase, par exemple le gel du blé à la montaison. Quand les sources
parlent de choses différentes (blé endurci ou non, dégâts graves, variété), le seuil a une **variante** :
`BLE.GEL.HIVER.ENDURCI`, `MAIS.CHALEUR.FLORAISON.GRAVE`.

Plusieurs lignes de `seuils.csv` peuvent décrire le même seuil (une par source). On en **retient une seule** ; les autres
restent dans `seuils.csv`, avec leur source, marquées `retenu = non`. L'ordre de choix :

1. la valeur déjà utilisée par l'application ;
2. une source primaire française (ARVALIS, INRAE, Terres Inovia…) plutôt qu'une source secondaire ou étrangère ;
3. la valeur propre au stade plutôt que celle du cycle entier ;
4. la plus récente.

Pour une valeur qui dépend de la région, on prend celle du 77 (zone du MVP) : colza en sol profond et climat océanique
dégradé, soja du groupe 000 au sud de l'Île-de-France. Les autres régions restent dans `seuils.csv`.

**Une valeur ou une plage.** Les seuils qui sont par nature une fenêtre gardent un minimum et un maximum : dates de semis,
degrés-jours, plages de température (vernalisation, optimum, froid de l'olivier), jours de vernalisation, indices
viticoles. Les autres ont **une seule valeur**. Si la source retenue donne une fourchette, on prend :
pour le gel et le froid, la borne la plus chaude (début des dégâts) ; pour la chaleur, la borne la plus basse ;
sinon le milieu. La colonne `raison_choix` le dit.

Colonnes ajoutées à `seuils.csv` : `seuil` (le code), `retenu` (`oui`, `non`, ou `min` / `max` pour une fenêtre faite
de deux lignes) et `raison_choix`.

`seuils_retenus.csv` a une ligne par seuil : le code, la culture, l'indicateur, la variable météo, la phase, la forme
(`VALEUR` ou `PLAGE`), la valeur ou les bornes, l'unité, la ligne retenue (`id_seuil_retenu`) et sa source
(`id_source`), les lignes écartées, la raison du choix, et `relecture`.

**À relire.** Les 130 seuils où il a fallu choisir entre plusieurs lignes, ou dont la ligne n'était pas encore relue,
sont marqués `relecture = À RELIRE`. Pour changer un choix, on modifie `choix_seuils.csv` puis on régénère ; le script
refuse un seuil qui aurait plusieurs lignes et aucun choix.

## Comment c'est organisé

```
seuils_toutes_cultures.csv (496 lignes : l'agrégat de recherche)
        │  outils/structurer_seuils.py
        ├── seuils.csv   414 valeurs chiffrées et sourcées ──┐
        ├── notes.csv     82 sans valeur ou sans source      ├── id_source → sources.csv
        └── listes.csv   codes permis                        ┘   (169 documents)
```

Les 496 lignes de l'agrégat sont toutes reprises : 414 dans `seuils.csv`, 82 dans `notes.csv`. Chaque ligne garde son numéro dans le tableau d'origine (`ligne_v2`), son paramètre et son stade d'origine. On peut donc toujours retrouver la ligne de départ.

### Lire une ligne de `seuils.csv`

Une ligne se lit comme une phrase :

> `BLE-030` : **pour le blé** (`culture_code`), **le gel** (`indicateur`), mesuré sur **la température minimale** (`variable_meteo`), **pendant la montaison** (`phase`), cause des dégâts à **−2 °C** (`valeur`, `unite`) **sous abri** (`mesure`). Source **S009** (`id_source`), **une seule source** (`statut`).

| Colonne | Ce qu'elle dit |
|---|---|
| `id_seuil` | Identifiant stable : code culture + numéro (`BLE-001`) |
| `culture_code`, `culture` | La culture (10 codes : BLE, ORGE, MAIS, COLZA, TOURNESOL, SOJA, BETTERAVE, POMME_DE_TERRE, VIGNE, OLIVIER) |
| `indicateur` | **Quoi** : ce que mesure le seuil, parmi 23 codes (liste ci-dessous). Remplace les 138 noms de paramètres d'origine |
| `variable_meteo` | Sur quelle donnée journalière on compare : `t_min`, `t_max`, `t_moy`, `t_sol`… (vide si ce n'est pas une température) |
| `phase`, `phase_fin` | **Quand** : la phase du cycle, parmi 12 codes. Remplace les 202 libellés de stade d'origine. `phase_fin` n'est rempli que pour un intervalle (ex. degrés-jours de `SEMIS` à `FLORAISON`) |
| `niveau` | `LETAL` si la valeur tue la plante ou l'organe ; vide sinon |
| `valeur`, `valeur_min`, `valeur_max` | La valeur, et la fourchette quand elle existe |
| `unite` | Unité normalisée (10 unités : `°C`, `°C·j`, `mm`, `jours`…) ; `unite_origine` garde le libellé d'origine quand il disait plus |
| `base_dj`, `plafond_dj` | Pour les degrés-jours : température de base et plafond (ex. base 6, plafond 30) |
| `mesure` | `ABRI` (station météo) ou `CHAMP` quand la source le précise : la culture est plus froide que l'abri (ARVALIS : −4 °C sous abri ≈ −6 à −7 °C au champ) |
| `conditions` | Précision de la source (variété, région, BBCH…) |
| `statut` | **Accord des sources**, parmi 4 codes : `CONCORDANTE`, `SOURCE_UNIQUE`, `CONTRADICTOIRE`, `ESTIMATION` |
| `nature_bornes` | `VALEUR_SEULE`, `FOURCHETTE_SOURCEE`, ou `FOURCHETTE_STADE_PROCHE` (fourchette publiée pour un stade voisin, expliquée dans `justification_bornes`) |
| `id_source`, `citation` | Le document (voir `sources.csv`) et le passage cité |
| `verifie_par`, `date_verif` | Qui a vérifié, et quand |
| `utilise_application` | `oui` si la valeur est dans le SQL de l'application |
| `parametre_origine`, `stade_origine`, `origine`, `ligne_v2` | Traçabilité vers le tableau de recherche |

### Les codes

**Indicateurs (23)**

| Famille | Codes |
|---|---|
| Températures de stress | `GEL`, `FROID` (froid non gélif, ex. +2 à +4 °C à la méiose des céréales), `CHALEUR` |
| Températures de développement | `T_BASE`, `T_PLAFOND`, `T_OPTIMALE`, `T_OPTIMALE_MIN`, `T_OPTIMALE_MAX`, `T_SOL_SEMIS` |
| Développement | `DEGRES_JOURS`, `JOURS_VERNALISATION`, `T_VERNALISATION`, `BESOIN_FROID`, `DUREE_CYCLE` (durée publiée ou observée, pas un maximum), `DUREE_MAX_CYCLE` |
| Eau | `BESOIN_EAU`, `DEFICIT_EAU`, `COEF_CULTURAL_KC` |
| Calendrier | `DATE_SEMIS`, `DATE_RECOLTE` |
| Autres | `INDICE_VITICOLE` (Huglin, Winkler, GST…), `RISQUE_MALADIE` |

**Phases (12, dans l'ordre du cycle)** : `SEMIS`, `LEVEE`, `VEGETATIF`, `HIVER`, `DEBOURREMENT` (vigne, olivier), `MONTAISON`, `MEIOSE`, `EPIAISON`, `FLORAISON`, `REMPLISSAGE`, `MATURITE`, et `CYCLE` (tout le cycle, la saison ou l'année).

La description de chaque code est dans `listes.csv` et dans l'onglet `listes` du fichier Excel.

### `notes.csv` : ce qui n'est pas un seuil

| `raison` | Lignes | Ce que c'est |
|---|---|---|
| `SANS_SOURCE` | 32 | Valeur chiffrée sans document, surtout la fiche résumé par culture du J1. À rattacher à une source avant tout usage |
| `NON_SOURCEE` | 28 | Jeu d'amorçage du prof (betterave, pomme de terre, soja…). **Ne pas utiliser dans un calcul** |
| `QUALITATIF` | 16 | Information utile mais sans seuil chiffré (périodes de semis, stades sensibles à l'eau) |
| `NON_TROUVEE` | 6 | Valeur cherchée mais pas trouvée |

Les valeurs de l'amorçage du prof restent dans les notes. Pour le soja, la betterave et la pomme de terre, des sources ont été trouvées le 11/12/2026 (section suivante).

## Sources trouvées pour le soja, la betterave et la pomme de terre (11/12/2026)

Jusqu'au 10/12, ces trois cultures n'avaient que les valeurs de l'amorçage du prof, sans source. 37 valeurs sourcées ont été ajoutées à l'agrégat (`origine = J2-recherche-11-12`, `verifie_par = À RELIRE`) :

| Amorçage | Betterave | Pomme de terre | Soja |
|---|---|---|---|
| Besoin en eau | 650 → **550 à 750 mm** (FAO) | 600 → **500 à 700 mm** (FAO) | 550 → **450 à 700 mm** (FAO) |
| Gel | −4 → **−5 °C** sur jeunes plantes (KWS, Réussir) ; pertes de 1 à 25 % entre −2 et −5 °C, plus fortes sous −5,5 °C (ITB, via Terre-net) | −2 → **−1 à −2 °C** (OMAFRA, Ontario) | 0 → **−2,8 °C** toléré peu de temps après la levée (RAP Québec, 2021) |
| Chaleur | 30 → **30 °C** en fin de cycle : baisse du sucre (FAO) | 28 → **30 °C** : arrêt de croissance (Manitoba Agriculture, FAO) | 35 → **35 °C** : croissance ralentie (FAO) |
| Température de base | 3 → **0 °C** (Lemaire et al. 2008, avec l'ITB) ; 1 °C pour l'apparition des feuilles (Milford 1985) ; 10 °C dans la convention américaine (Nebraska) : contradictoire ; germination efficace à 7-10 °C (FAO) | 7 → **7 °C** (Manitoba Agriculture) | 10 → **10 °C** (FAO) **contre 6 °C** (Terres Inovia) : contradictoire |
| Optimum | 18-22 → **20-25 °C** le jour en fin de cycle (FAO) | 15-20 → **18-20 °C** en moyenne journalière (FAO) ; 21 °C (Manitoba) | 20-30 → croissance ralentie sous **18 °C** (FAO) |
| Degrés-jours à maturité | 2400 → semis-levée **120 à 150 °C·j** et levée-récolte **2 400 à 2 800 °C·j**, base 0 (Larousse agricole, Lemaire et al.) ; 1 278 à 1 611 °C·j en base 10 (Nebraska) | 1500 → levée-maturité **1 833 à 2 167 °C·j** en base 7,2 (Nebraska, converti des °F) ; 850 à 1 000 P-days (Manitoba, autre unité) | 1500 → **1 300 à 1 400** pour les variétés très précoces, base non précisée (Terres Inovia, via Réussir) |

Les pages de la FAO (« Crop information ») ont été retirées du site fao.org. Elles ont été lues sur archive.org, et l'URL de l'archive est dans la colonne `url`. Les degrés-jours dépendent de la base choisie : une valeur n'est comparable qu'à une autre de même base (colonnes `base_dj` et `plafond_dj` du référentiel). Les valeurs du Nebraska sont publiées en °F·j et ont été converties (÷ 1,8). Il manque encore une source française récente (ITB, Arvalis), dont les sites refusent la lecture automatique.

## Ce qui a changé de la v1 (09/12) à la v2 (11/12)

- **Deux colonnes ajoutées** : `Nature des bornes` et `Justification bornes`.
- **7 fourchettes sourcées** :

| Culture | Seuil | Fourchette | Source |
|---|---|---|---|
| Blé | degrés-jours semis → épi 1 cm | 650 à 1 250 | ARVALIS |
| Blé | degrés-jours épiaison → maturité | 700 à 850 | ARVALIS |
| Blé | vernalisation | 45 à 60 jours | ARVALIS |
| Maïs | besoin en eau | 500 à 800 mm | FAO |
| Maïs | degrés-jours à maturité | 1 600 à 2 100 | ARVALIS |
| Tournesol | chaleur à la floraison | 33 à 35 °C | Terres Inovia |
| Vigne | gel à la pointe verte | −4 à −2 °C | MAPAQ |

- **Eau du colza et du maïs** : meilleure source, ligne marquée « qualitative ».
- **Tournesol, semis → floraison** : 1 040 °C·j, estimation calculée.
- **Vigne** : fenêtre de l'indice de Huglin déplacée dans `valeur`.
- **Tournesol, degrés-jours à maturité** : passé à « vérifiée ».
- **11/12/2026** : `verifie_par` complété par Lord sur toutes les lignes.

Dans le référentiel structuré, la colonne `Justification bornes` n'est reprise que pour les 7 fourchettes de stade voisin. Ailleurs, elle répétait le même texte générique, et elle contredisait parfois `Nature des bornes`. `nature_bornes` est donc recalculée à partir des valeurs : fourchette présente ou non.

## Régénérer

Depuis la racine du dépôt, avec le venv :

```
python outils/structurer_seuils.py docs/seuils-toutes-cultures/seuils_toutes_cultures.csv docs/seuils-toutes-cultures
```

Pour ajouter une valeur : une ligne dans `seuils_toutes_cultures.csv`, avec sa source complète, puis on régénère. Le script refait l'Excel de l'agrégat et tout le référentiel.

Le script contient toutes les règles de classement : quel paramètre donne quel indicateur, quel libellé donne quelle phase. Pour corriger un classement, on change la règle dans le script, puis on régénère. On ne modifie jamais à la main les fichiers du dossier `referentiel/`, sauf `choix_seuils.csv`, qui contient les choix de l'équipe.

L'ancien tableau v1 et son Excel à un onglet par culture restent dans l'historique git (commit `e8bc29f`). `outils/fusion_seuils.py` est l'outil qui avait fusionné les fichiers du J1 et du J2 en ce tableau.
