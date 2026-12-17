# Inventaire des sources climatiques : Open-Meteo, DRIAS, NEX-GDDP

FLORA2050 (SAÉ 3.01, groupe FA2). État au 17/12/2026.

Ce document dit, pour chacune de nos trois sources de projections climatiques, quels modèles et quels
scénarios elle propose, quelles variables chaque modèle fournit, et à quelles fonctionnalités elle sert.

**D'où viennent les chiffres**

| Source | Comment on l'a vérifié |
|---|---|
| Open-Meteo | Requête du 17/12/2026 sur Melun (48,54 ; 2,66), années 1991 et 2049, 7 modèles × 19 variables journalières. Bilans de complétude de nos séries (`export/bilan_completude.csv`). |
| NEX-GDDP | Catalogue THREDDS de la NASA lu le 17/12/2026 (premier dossier de simulation de chaque modèle et scénario). Une partie du catalogue n'a pas répondu : ces cases sont marquées « non vérifié ». Bilans de complétude de nos séries. |
| DRIAS | Fichiers commandés sur le portail et importés (27/11/2026). Le reste de l'offre du portail n'a **pas** été relu : il faut un compte. |

Dans les tableaux : ✅ fourni · ⚠️ fourni en partie · ❌ absent · **?** non vérifié.

---

## 1. Vue d'ensemble

| | **Open-Meteo** | **DRIAS-2020** | **NEX-GDDP-CMIP6** |
|---|---|---|---|
| Producteur | Open-Meteo, d'après le programme CMIP6 (HighResMIP) | Météo-France (CNRM), CERFACS, IPSL | NASA |
| Accès | API, avec quota d'appels | Portail, compte obligatoire, une commande par simulation, fichiers NetCDF | Serveur THREDDS de la NASA, sans compte ni quota, fichiers NetCDF |
| Modèles | 7 | 1 chez nous (le portail en propose d'autres, **?**) | 35 sur le serveur, 30 chez nous |
| Scénarios | 1 : HighResMIP, proche du RCP 8.5 | RCP 4.5, RCP 8.5 (RCP 2.6 sur le portail, non pris) | SSP2-4.5, SSP5-8.5 |
| Période chez nous | 01/07/1990 → 31/12/2050 (EC_Earth3P_HR : 01/01/2050) | 01/01/1990 → 31/12/2100 | 01/01/1990 → 2100 |
| Résolution | modèles de 20 à 51 km ; données ramenées à 10 km par l'API | 8 km (grille SAFRAN) | 25 km (0,25°) |
| Correction sur des observations | ❌ | ✅ méthode ADAMONT, sur SAFRAN (France) | ✅ sur une base mondiale |
| Écart de température moyenne avec SAFRAN, 1991-2020, 150 communes | 0,40 °C | 0,12 °C (avantagé : corrigé sur SAFRAN) | non mesuré |
| Jours incohérents (min > max, moyenne hors de l'intervalle) | 0,02 % à 0,92 % selon le modèle ; jusqu'à 30 % des jours à certains points | 0 | 0 (0,001 % pour un modèle) |
| Points de grille, France | 6 399 | 9 872 | 1 136 |
| Points de grille, 77 | 89 | 108 | — |
| Licence | CC BY 4.0, mention obligatoire | Licence Ouverte (conditions du portail à relire) | à clarifier : CC BY-SA 4.0, CC BY 4.0 ou CC0 selon les fichiers |

---

## 2. Open-Meteo

### 2.1 Modèles

| Modèle | Institut | Résolution du modèle | Fin des données | Jours incohérents |
|---|---|---|---|---|
| `MRI_AGCM3_2_S` | MRI (Japon) | 20 km | 31/12/2050 | 0,21 % |
| `EC_Earth3P_HR` | Consortium EC-Earth (Europe) | 29 km | **01/01/2050** | 0,24 % |
| `NICAM16_8S` | JAMSTEC (Japon) | 31 km | 31/12/2050 | 0,06 % |
| `MPI_ESM1_2_XR` | Max Planck Institute (Allemagne) | 51 km | 31/12/2050 | 0,09 % |
| `CMCC_CM2_VHR4` | CMCC (Italie) | 30 km | 31/12/2050 | 0,20 % |
| `HiRAM_SIT_HR` | AS-RCEC (Taïwan) | 25 km | 31/12/2050 | 0,02 % |
| `FGOALS_f3_H` | CAS (Chine) | 28 km | 31/12/2050 | **0,92 %** |

### 2.2 Variables par modèle

| Variable (nom de l'API) | MRI | EC_Earth | NICAM | MPI | CMCC | HiRAM | FGOALS |
|---|---|---|---|---|---|---|---|
| Température moyenne, max, min | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Pluie totale (`precipitation_sum`) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Pluie seule (`rain_sum`) | ⚠️ | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ |
| Neige (`snowfall_sum`) | ⚠️ | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ |
| Rayonnement solaire (`shortwave_radiation_sum`) | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ |
| Nébulosité (`cloud_cover_mean`) | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ |
| Humidité relative moyenne | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Humidité relative min et max | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Point de rosée moyen | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Point de rosée min et max | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Vent moyen | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Vent max | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| Pression au niveau de la mer | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Humidité du sol, 0-10 cm | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| ETP (`et0_fao_evapotranspiration_sum`) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Variables présentes / 19** | **19** (2 en partie) | **19** | 18 | 14 | 14 | 12 | 11 |

⚠️ MRI : pluie seule et neige présentes sur 304 jours sur 365 en 1991 et en 2049.

**À retenir**

- **Le plus complet : `MRI_AGCM3_2_S`**, seul complet jusqu'à fin 2050 avec l'humidité du sol. C'est aussi le modèle conseillé par l'énoncé. `EC_Earth3P_HR` est aussi complet, mais il s'arrête au 01/01/2050.
- **ETP de Penman-Monteith** (rayonnement, humidité, vent) : possible pour 6 modèles sur 7, pas pour `CMCC_CM2_VHR4` (pas de rayonnement).
- **Humidité du sol** : 2 modèles seulement, et sur 10 cm de profondeur, pas sur la zone des racines.
- **`et0` d'Open-Meteo** : le champ répond, mais l'enseignant signale des valeurs nettement au-dessus d'un calcul de Hargreaves. À contrôler avant tout usage.
- **Ce qu'on charge aujourd'hui** : les 4 variables du contrat (T min, T max, T moyenne, pluie).

---

## 3. DRIAS-2020

### 3.1 Modèles et scénarios

| Couple de modèles (global / régional) | Scénarios chez nous | Période | Complétude | Jours incohérents |
|---|---|---|---|---|
| `CNRM-CERFACS-CNRM-CM5` / `CNRM-ALADIN63` | RCP 4.5, RCP 8.5 | 1990 → 2100 | 100 % | 0 |

Le portail DRIAS propose d'autres couples de modèles (ensemble EURO-CORDEX) et le RCP 2.6. **?** : liste à relever sur le portail. On n'a pris qu'ALADIN63 (décision du 28/11/2026).

### 3.2 Variables

| Variable | Chez nous | Sur le portail |
|---|---|---|
| Température min, max, moyenne (`tasminAdjust`, `tasmaxAdjust`, `tasAdjust`) | ✅ | ✅ |
| Pluie totale (`prtotAdjust`) | ✅ | ✅ |
| Neige, humidité, rayonnement, vent, ETP | ❌ non commandés | **?** à vérifier sur le portail |

**À retenir**

- **La source la plus juste pour la France** : corrigée sur les observations, grille de 8 km, aucun trou ni aucune incohérence.
- **Un seul modèle** chez nous : aucune fourchette entre modèles.
- **Va jusqu'en 2100** et propose deux scénarios.
- Les projections de nappes du projet Explore2 utilisent les mêmes chaînes de modèles **(?)** : une nappe et un climat issus de la même simulation, sans mélange.

---

## 4. NEX-GDDP-CMIP6

### 4.1 Variables possibles

`tasmin`, `tasmax`, `tas` (températures), `pr` (pluie), `hurs` (humidité relative), `huss` (humidité
spécifique), `rsds` (rayonnement solaire), `rlds` (rayonnement infrarouge), `sfcWind` (vent).
Jamais : neige, humidité du sol, ETP.

### 4.2 Modèles

« Chez nous » : séries importées pour la France (T min, T max, T moyenne, pluie). Les colonnes de scénario
disent ce que le serveur fournit en plus.

| Modèle | Chez nous | SSP2-4.5 | SSP5-8.5 |
|---|---|---|---|
| `ACCESS-CM2` | oui | complet | complet |
| `ACCESS-ESM1-5` | oui | complet | ? |
| `BCC-CSM2-MR` | oui | sans `hurs` | ? |
| `CanESM5` | oui | complet | ? |
| `CESM2` | non | sans `tasmin`, `tasmax` | sans `tasmin`, `tasmax` |
| `CESM2-WACCM` | non | sans `tasmin`, `tasmax` | ? |
| `CMCC-CM2-SR5` | non | ? | complet |
| `CMCC-ESM2` | oui | complet | complet |
| `CNRM-CM6-1` | oui | ? | complet |
| `CNRM-ESM2-1` | oui | complet | ? |
| `EC-Earth3` | oui | complet | complet |
| `EC-Earth3-Veg-LR` | oui | complet | complet |
| `FGOALS-g3` | oui | complet | complet |
| `GFDL-CM4` | oui | complet | complet |
| `GFDL-ESM4` | oui | complet | complet |
| `GISS-E2-1-G` | oui | complet | ? |
| `HadGEM3-GC31-LL` | oui | complet | complet |
| `HadGEM3-GC31-MM` | oui | ? ; **incomplet chez nous** (s'arrête au 30/12/2009) | ? |
| `IITM-ESM` | non | sans `tasmin`, `tasmax` | sans `tasmin`, `tasmax` |
| `INM-CM4-8` | oui | ? | complet |
| `INM-CM5-0` | oui | complet | complet |
| `IPSL-CM6A-LR` | oui | sans `huss` | sans `huss` |
| `KACE-1-0-G` | oui | complet | complet |
| `KIOST-ESM` | oui | complet | complet |
| `MIROC-ES2L` | oui | complet | complet |
| `MIROC6` | oui | ? | sans `huss` |
| `MPI-ESM1-2-HR` | oui | complet | ? |
| `MPI-ESM1-2-LR` | oui | complet | complet |
| `MRI-ESM2-0` | oui | complet | complet |
| `NESM3` | oui | ? | sans `hurs`, `huss` |
| `NorESM2-LM` | oui | ? | ? |
| `NorESM2-MM` | oui | ? | complet |
| `TaiESM1` | oui | complet | complet |
| `UKESM1-0-LL` | oui | ? | complet |

`GFDL-CM4_gr2` (variante de grille de `GFDL-CM4`) n'est pas listé.

**À retenir**

- **15 modèles complets sur les 2 scénarios** (9 variables) : ACCESS-CM2, CMCC-ESM2, EC-Earth3, EC-Earth3-Veg-LR, FGOALS-g3, GFDL-CM4, GFDL-ESM4, HadGEM3-GC31-LL, INM-CM5-0, KACE-1-0-G, KIOST-ESM, MIROC-ES2L, MPI-ESM1-2-LR, MRI-ESM2-0, TaiESM1. Ils permettent tous l'ETP de Penman-Monteith.
- **Écartés** : CESM2, CESM2-WACCM et IITM-ESM n'ont ni T min ni T max (gel et chaleur impossibles), d'où 30 modèles chez nous sur 35.
- **À ne pas retenir** : `HadGEM3-GC31-MM` en SSP2-4.5, incomplet.
- **Calendriers** : 360 jours par an pour HadGEM3, KACE et UKESM (98 % des dates du calendrier réel) ; sans 29 février pour la plupart des autres (99,9 %). L'adaptateur gère les deux.

---

## 5. À quoi sert chaque source

Décidé le 17/12/2026 : DRIAS reste dans le MVP, avec un sélecteur de source (comme le dit `architecture.md` §0 du dépôt de l'application). Le reste du tableau est une proposition pour le palier 2. Les numéros sont ceux du backlog du J1.

| Fonctionnalité | Palier | Source | Pourquoi celle-là |
|---|---|---|---|
| Verdict et carte du blé dans le 77 (1.1 à 1.3, 4.1, 4.2) | MVP | **Open-Meteo**, 7 modèles | fourchette entre 7 modèles (l'énoncé demande d'en comparer au moins 2) ; source attendue par l'énoncé |
| Résumé climatique de la commune : gel, chaleur, pluie (3.3) | MVP | **Open-Meteo** | mêmes séries que le verdict |
| Verdict du blé dans le 77 avec DRIAS, au choix par le sélecteur de source | MVP | **DRIAS** (CNRM-CM5/ALADIN63, RCP 4.5 et RCP 8.5) | source la plus juste pour la France (écart à SAFRAN 0,12 °C contre 0,40 °C) ; les deux sources ne sont jamais mélangées |
| Toute la France, 10 cultures | palier 2 | Open-Meteo, puis DRIAS et NEX | le code ne change pas : il faut seulement une base plus grande |
| Comparaison des modèles (6.1 à 6.5) | palier 2 | **NEX**, 30 modèles | fourchette bien plus solide qu'avec 7 modèles |
| Comparaison des scénarios (« et si on réduit les émissions ? ») | palier 2 | **DRIAS** (RCP 4.5 / 8.5) et **NEX** (SSP2-4.5 / 5-8.5) | Open-Meteo n'a qu'un scénario |
| Comparaison avec la période de référence (3.4) | palier 2 | la même source que le futur ; **SAFRAN** pour le climat observé | on ne compare qu'au sein d'une même source |
| Après 2050 | palier 2 | **DRIAS**, **NEX** | Open-Meteo s'arrête en 2050 |
| Stress hydrique précis : ETP de Penman-Monteith, bilan par stade | palier 2 | **NEX** (15 modèles complets), **Open-Meteo** (6 modèles) ; DRIAS si le portail fournit les variables | il faut rayonnement, humidité et vent |
| Humidité du sol | palier 2 | **Open-Meteo** (MRI, EC_Earth, 10 cm) ; sinon notre bilan hydrique avec la réserve utile INRAE | NEX ne la fournit pas |
| Protection du blé par la neige | palier 2 | **Open-Meteo** (4 modèles) ; DRIAS **?** | NEX ne fournit pas la neige |
| Risque de maladie (mildiou), chaleur aggravée par l'air sec | palier 2 | Open-Meteo, NEX | il faut l'humidité |
| Nappes : niveau en été, risque de restriction d'irrigation | palier 2 | Hub'Eau (BRGM) pour le passé ; Explore2, avec **DRIAS**, pour le futur **?** | seuils officiels : arrêtés sécheresse ; utile pour le maïs, la betterave, la pomme de terre |
| Décalage des zones de culture d'ici 2050 (8.x, effet « waouh » du J4) | palier 2 | **NEX** et **DRIAS** | plusieurs modèles et scénarios pour une carte nuancée |

**Règles communes**

- Une variable journalière n'est jamais prise dans une source pour compléter les séries d'une autre : ce
  ne serait pas la même météo simulée le même jour. Une donnée fixe (réserve utile, latitude) peut l'être.
- Quand une variable manque à un modèle, on utilise une formule de repli (Hargreaves au lieu de
  Penman-Monteith, notre bilan au lieu de l'humidité du sol fournie), et le résultat est marqué « moins précis ».
- La source et le scénario sont nommés à côté de chaque résultat. On ne compare que des résultats d'une même source.

---

## 6. Reste à vérifier

1. **DRIAS** : relever sur le portail la liste des couples de modèles et des variables (humidité, rayonnement, vent, neige, ETP). Il faut le compte.
2. **NEX** : relire les cases « ? » quand le serveur de la NASA répond mieux.
3. **Open-Meteo** : le test porte sur un seul point (Melun) et deux années. À refaire sur quelques points avant de charger de nouvelles variables.
4. **Explore2** : confirmer que les projections de nappes existent pour la nappe de Champigny, et sur quelles chaînes de modèles.
5. **Licences** : conditions du portail DRIAS et licence de NEX, avant toute publication.
