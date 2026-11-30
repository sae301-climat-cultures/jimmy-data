# Incohérences de température dans les données Open-Meteo

FLORA2050 (SAÉ 3.01, groupe FA2). Du pôle DEV au pôle DATA. Mesures du 30/11/2026.

## En bref

Certains jours, les trois températures d'une même journée **se contredisent** : la moyenne sort de l'intervalle
entre le minimum et le maximum, ou le minimum dépasse le maximum.

- Les **7 modèles** Open-Meteo sont concernés.
- En moyenne c'est rare (moins de 0,25 % des jours, sauf FGOALS à 0,9 %), mais certains points montent
  à **30 % des jours** pour un modèle.
- L'écart est le plus souvent petit (quelques dixièmes de degré), parfois grand (jusqu'à 6,1 °C).

## Ce qui a été examiné

| | |
|---|---|
| Source | Open-Meteo, API climat |
| Scénario | `HIGHRESMIP` pour les 7 modèles (un seul disponible, proche du RCP8.5) |
| Période | du 01/07/1990 au 31/12/2050, passé simulé et futur dans la même série (`EC_Earth3P_HR` s'arrête au 01/01/2050) |
| Zone | France métropolitaine : 6 399 points de grille, 34 746 communes |
| Règle | un jour est compté si `t_min > t_max`, ou si `t_moy` sort de `[t_min ; t_max]`, au-delà de 0,01 °C |

Les dates sont **simulées par les modèles** : ce n'est pas la météo réellement observée ces jours-là.

## Deux exemples pour comprendre

Point `P_41.50_9.00` (Monacia-d'Aullène, Corse), modèle `MRI_AGCM3_2_S` :

| Date simulée | Min | Moyenne | Max | Problème |
|---|---|---|---|---|
| 29/06/2040 | 21,7 | 20,9 | 20,8 | le minimum dépasse le maximum (écart 0,9 °C) |
| 04/05/1992 | **14,8** | **11,5** | **8,7** | tout est inversé (écart 6,1 °C, le plus grand trouvé) |

## Ampleur par modèle

| Modèle | Jours incohérents (moyenne France) | Écart médian | 95 % des écarts sous | Écart maximal | Jours incohérents avec un écart de plus de 1 °C |
|---|---|---|---|---|---|
| `FGOALS_f3_H` | 0,904 % | 0,5 °C | 1,9 °C | 5,7 °C | 20,7 % |
| `EC_Earth3P_HR` | 0,239 % | 0,3 °C | 1,3 °C | 4,5 °C | 7,6 % |
| `MRI_AGCM3_2_S` | 0,211 % | 0,4 °C | 1,8 °C | 6,1 °C | 14,8 % |
| `CMCC_CM2_VHR4` | 0,203 % | 0,3 °C | 1,5 °C | 5,6 °C | 11,5 % |
| `MPI_ESM1_2_XR` | 0,094 % | 0,3 °C | 1,5 °C | 5,2 °C | 11,1 % |
| `NICAM16_8S` | 0,058 % | 0,3 °C | 1,2 °C | 5,4 °C | 7,4 % |
| `HiRAM_SIT_HR` | 0,016 % | 0,2 °C | 0,8 °C | 3,1 °C | 2,6 % |

FGOALS à 0,9 % représente environ 3 jours par an en moyenne.

## Un exemple courant par modèle

Pour chaque modèle : un jour d'écart typique, pris au point que ce modèle touche le plus. Températures en °C,
valeurs en cause en gras.

| Modèle | Point le plus touché | Jours incohérents à ce point | Date | Min | Moy | Max | Problème |
|---|---|---|---|---|---|---|---|
| `MRI_AGCM3_2_S` | `P_48.00_-4.75`, Plogoff (29) | 30,1 % | 15/03/2042 | **7,5** | **7,3** | 7,0 | min et moy > max |
| `FGOALS_f3_H` | `P_48.00_-4.50`, Audierne (29) | 26,8 % | 01/08/2003 | **16,6** | **17,0** | 16,5 | min et moy > max |
| `EC_Earth3P_HR` | `P_47.25_-3.00`, Locmaria (56) | 20,9 % | 28/10/1990 | **13,1** | **12,8** | 12,7 | min et moy > max |
| `MPI_ESM1_2_XR` | `P_48.75_-1.75`, Granville (50) | 20,2 % | 17/12/1995 | 9,8 | **9,4** | 9,8 | moy < min |
| `CMCC_CM2_VHR4` | `P_41.50_9.10`, Figari (2A) | 18,7 % | 30/09/2050 | **24,3** | **24,4** | 23,7 | min et moy > max |
| `NICAM16_8S` | `P_48.00_-4.50`, Audierne (29) | 14,8 % | 31/07/2022 | **15,8** | **15,6** | 15,5 | min et moy > max |
| `HiRAM_SIT_HR` | `P_48.00_-4.50`, Audierne (29) | 10,7 % | 31/05/2034 | 12,1 | **12,9** | 12,7 | moy > max |

## Le pire jour de chaque modèle

| Modèle | Point | Date | Min | Moy | Max | Écart |
|---|---|---|---|---|---|---|
| `MRI_AGCM3_2_S` | `P_41.50_9.00`, Monacia-d'Aullène (2A) | 04/05/1992 | 14,8 | 11,5 | 8,7 | **6,1 °C** |
| `FGOALS_f3_H` | `P_42.20_8.70`, Balogna (2A) | 27/06/2034 | 21,2 | 19,5 | 15,5 | 5,7 °C |
| `CMCC_CM2_VHR4` | `P_42.30_9.50`, Chiatra (2B) | 12/09/2002 | 22,9 | 20,8 | 17,3 | 5,6 °C |
| `NICAM16_8S` | `P_42.60_9.40`, Rutali (2B) | 30/05/2022 | 15,8 | 14,6 | 10,4 | 5,4 °C |
| `MPI_ESM1_2_XR` | `P_41.50_9.00`, Monacia-d'Aullène (2A) | 30/06/2011 | 19,1 | 16,7 | 13,9 | 5,2 °C |
| `EC_Earth3P_HR` | `P_48.80_-3.50`, Trégastel (22) | 05/05/2017 | 10,6 | 8,2 | 6,1 | 4,5 °C |
| `HiRAM_SIT_HR` | `P_41.50_9.00`, Monacia-d'Aullène (2A) | 04/07/2011 | 20,6 | 19,1 | 17,5 | 3,1 °C |

La commune indiquée est la plus proche du point parmi celles qui y sont rattachées.

## Où cela se concentre

Les cinq points les plus touchés, tous modèles confondus : Monacia-d'Aullène, Audierne, Figari, Granville et
Plonéour-Lanvern, avec 8,9 à 11,8 % des jours. Ils semblent proches du littoral (à vérifier). Le taux moyen
varie peu avec l'altitude du point (0,23 à 0,31 % selon la tranche).

## D'où cela vient (hypothèse)

Le projet l'explique par le fait qu'Open-Meteo **corrige chaque variable séparément** : le minimum, la moyenne et
le maximum sont ajustés chacun de leur côté et peuvent se croiser. L'arrondi au dixième joue aussi sur les petits
écarts. **Ce n'est pas démontré**, en particulier pour les gros écarts.

## Pourquoi cela compte

Le moteur de calcul utilisera le minimum pour le gel, le maximum pour la chaleur et la moyenne pour la croissance
de la plante (degrés-jours).

- La note de conception (§6) prévoit de remplacer une moyenne incohérente par `(t_min + t_max) / 2`.
- **Rien n'est prévu quand le minimum dépasse le maximum**, un cas fréquent parmi ces jours.

## Les autres sources

Sur les mêmes contrôles : DRIAS n'a aucune incohérence. NEX-GDDP non plus, sauf `INM-CM5-0` en `SSP245`
(795 jours signalés, pas encore examinés).

## Décisions demandées à DATA

Les valeurs des sources ne sont **pas corrigées** par le pipeline (contrat d'interface) : elles sont signalées.

1. **Que faire d'un jour où le minimum dépasse le maximum ?**
   *Proposition DEV :* le traiter comme une donnée manquante pour les règles de température.
2. **Que faire des points les plus touchés ?**
   *Proposition DEV :* les marquer comme moins fiables dans le badge de fiabilité, au-delà d'un seuil à fixer.
3. **Garder `FGOALS_f3_H` dans les synthèses ?** C'est le modèle le plus touché en moyenne.
   *Proposition DEV :* le garder, avec le traitement des points 1 et 2.
