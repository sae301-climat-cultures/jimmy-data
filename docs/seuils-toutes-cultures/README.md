# Seuils de toutes les cultures : référentiel structuré (v2 du 11/12/2026)

Ce dossier rassemble tous les seuils de cultures relevés pendant la SAÉ 3.01 (J1 et J2), pour 10 cultures. Il contient deux choses :

| Fichier | Contenu | À utiliser pour |
|---|---|---|
| `referentiel/referentiel_seuils.xlsx` | Les 4 tableaux ci-dessous, en onglets avec filtres | **Lire et chercher** : c'est le fichier à ouvrir |
| `referentiel/seuils.csv` | 290 seuils chiffrés, une ligne par valeur | Préparer des règles pour le moteur |
| `referentiel/sources.csv` | 127 documents, une ligne par document | Retrouver une source |
| `referentiel/notes.csv` | 82 informations sans seuil utilisable | Mémoire de recherche, à ne pas calculer |
| `referentiel/listes.csv` | Les valeurs permises de chaque colonne codée | Comprendre un code |
| `seuils_toutes_cultures.csv` | Le tableau de recherche v2 d'origine : 372 lignes, 21 colonnes, tel quel | Archive : c'est la matière première |

Tout a été vérifié par Lord le 11/12/2026 (`verifie_par`, `date_verif`).

L'application n'utilise **aucun** de ces fichiers directement. Les règles qu'elle applique sont dans `sae301-climat-cultures/sql/04_referentiel_candidat.sql`. La colonne `utilise_application = oui` marque les 40 seuils qui en viennent.

## Comment c'est organisé

```
seuils_toutes_cultures.csv (372 lignes, recherche brute)
        │  outils/structurer_seuils.py
        ├── seuils.csv   290 valeurs chiffrées et sourcées ──┐
        ├── notes.csv     82 sans valeur ou sans source      ├── id_source → sources.csv (127 documents)
        └── listes.csv   codes permis                        ┘
```

Les 372 lignes du tableau de recherche sont toutes reprises : 290 dans `seuils.csv`, 82 dans `notes.csv`. Chaque ligne garde son numéro dans le tableau d'origine (`ligne_v2`), son paramètre et son stade d'origine. On peut donc toujours retrouver la ligne de départ.

### Lire une ligne de `seuils.csv`

Une ligne se lit comme une phrase :

> `BLE-030` : **pour le blé** (`culture_code`), **le gel** (`indicateur`), mesuré sur **la température minimale** (`variable_meteo`), **pendant la montaison** (`phase`), cause des dégâts à **−2 °C** (`valeur`, `unite`) **sous abri** (`mesure`). Source **S009** (`id_source`), **une seule source** (`statut`).

| Colonne | Ce qu'elle dit |
|---|---|
| `id_seuil` | Identifiant stable : code culture + numéro (`BLE-001`) |
| `culture_code`, `culture` | La culture (10 codes : BLE, ORGE, MAIS, COLZA, TOURNESOL, SOJA, BETTERAVE, POMME_DE_TERRE, VIGNE, OLIVIER) |
| `indicateur` | **Quoi** : ce que mesure le seuil, parmi 21 codes (liste ci-dessous). Remplace les 138 noms de paramètres d'origine |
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

**Indicateurs (21)**

| Famille | Codes |
|---|---|
| Températures de stress | `GEL`, `CHALEUR` |
| Températures de développement | `T_BASE`, `T_PLAFOND`, `T_OPTIMALE`, `T_OPTIMALE_MIN`, `T_OPTIMALE_MAX`, `T_SOL_SEMIS` |
| Développement | `DEGRES_JOURS`, `JOURS_VERNALISATION`, `T_VERNALISATION`, `BESOIN_FROID`, `DUREE_MAX_CYCLE` |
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

Conséquence : **le soja, la betterave et la pomme de terre n'ont encore aucun seuil sourcé.** Toutes leurs valeurs sont dans les notes.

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
python outils/structurer_seuils.py <tableau de recherche v2.csv> docs/seuils-toutes-cultures
```

Le script contient toutes les règles de classement : quel paramètre donne quel indicateur, quel libellé donne quelle phase. Pour corriger un classement, on change la règle dans le script, puis on régénère. On ne modifie pas les CSV à la main.

L'ancien tableau v1 et son Excel à un onglet par culture restent dans l'historique git (commit `e8bc29f`). `outils/fusion_seuils.py` est l'outil qui avait fusionné les fichiers du J1 et du J2 en ce tableau.
