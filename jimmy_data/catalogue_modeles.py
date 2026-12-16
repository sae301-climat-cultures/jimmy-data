"""Origine et résolution de chaque modèle climatique (table dim_modele de l'application).

D'où viennent ces valeurs (relevé du 30/11/2026) :
  - NEX-GDDP-CMIP6 : attribut cmip6_institution_id et resolution_id (0,25°) des fichiers NetCDF téléchargés ;
  - Open-Meteo : tableau des modèles de https://open-meteo.com/en/docs/climate-api ; les données sont ramenées
    à 10 km (ERA5-Land) par l'API ;
  - DRIAS-2020 : attributs des fichiers (institute_id CNRM, model_id CNRM-ALADIN63), grille SAFRAN de 8 km.
resolution_km garde le sens de 02_donnees_reference.sql : celle du modèle pour Open-Meteo, celle de la grille
livrée pour NEX et DRIAS. resolution_donnees_km est toujours celle de la grille des séries.
"""
from __future__ import annotations

INSTITUTS = {                       # cmip6_institution_id → libellé (80 caractères au plus en base)
    "AS-RCEC": "AS-RCEC, Academia Sinica (Taïwan)",
    "BCC": "BCC, Beijing Climate Center (Chine)",
    "CAS": "CAS, Académie chinoise des sciences (Chine)",
    "CCCma": "CCCma, Environnement et Changement climatique Canada (Canada)",
    "CMCC": "CMCC (Italie)",
    "CNRM-CERFACS": "CNRM-CERFACS (France)",
    "CSIRO": "CSIRO (Australie)",
    "CSIRO-ARCCSS": "CSIRO-ARCCSS (Australie)",
    "EC-Earth-Consortium": "Consortium EC-Earth (Europe)",
    "INM": "INM, Académie des sciences de Russie (Russie)",
    "IPSL": "IPSL (France)",
    "KIOST": "KIOST (Corée du Sud)",
    "MIROC": "MIROC : JAMSTEC, AORI, NIES, R-CCS (Japon)",
    "MOHC": "Met Office Hadley Centre (Royaume-Uni)",
    "MPI-M": "Max Planck Institute (Allemagne)",
    "MRI": "MRI (Japon)",
    "NASA-GISS": "NASA GISS (États-Unis)",
    "NCC": "NCC, consortium NorESM (Norvège)",
    "NIMS-KMA": "NIMS-KMA (Corée du Sud)",
    "NOAA-GFDL": "NOAA GFDL (États-Unis)",
    "NUIST": "NUIST (Chine)",
}

NEX_INSTITUTION = {
    "ACCESS-CM2": "CSIRO-ARCCSS", "ACCESS-ESM1-5": "CSIRO", "BCC-CSM2-MR": "BCC", "CMCC-ESM2": "CMCC",
    "CNRM-CM6-1": "CNRM-CERFACS", "CNRM-ESM2-1": "CNRM-CERFACS", "CanESM5": "CCCma",
    "EC-Earth3": "EC-Earth-Consortium", "EC-Earth3-Veg-LR": "EC-Earth-Consortium", "FGOALS-g3": "CAS",
    "GFDL-CM4": "NOAA-GFDL", "GFDL-ESM4": "NOAA-GFDL", "GISS-E2-1-G": "NASA-GISS", "HadGEM3-GC31-LL": "MOHC",
    "HadGEM3-GC31-MM": "MOHC", "INM-CM4-8": "INM", "INM-CM5-0": "INM", "IPSL-CM6A-LR": "IPSL",
    "KACE-1-0-G": "NIMS-KMA", "KIOST-ESM": "KIOST", "MIROC-ES2L": "MIROC", "MIROC6": "MIROC",
    "MPI-ESM1-2-HR": "MPI-M", "MPI-ESM1-2-LR": "MPI-M", "MRI-ESM2-0": "MRI", "NESM3": "NUIST",
    "NorESM2-LM": "NCC", "NorESM2-MM": "NCC", "TaiESM1": "AS-RCEC", "UKESM1-0-LL": "MOHC",
}

OPEN_METEO = {                      # code API → (institution, résolution du modèle en km)
    "CMCC_CM2_VHR4": ("CMCC", 30), "FGOALS_f3_H": ("CAS", 28), "HiRAM_SIT_HR": ("AS-RCEC", 25),
    "MRI_AGCM3_2_S": ("MRI", 20), "EC_Earth3P_HR": ("EC-Earth-Consortium", 29),
    "MPI_ESM1_2_XR": ("MPI-M", 51), "NICAM16_8S": ("MIROC", 31),
}
# NICAM : la documentation d'Open-Meteo l'attribue à la JAMSTEC seule
LIBELLES_PARTICULIERS = {("OPEN_METEO", "NICAM16_8S"): "JAMSTEC (Japon)"}

DRIAS = {"CNRM-CERFACS-CNRM-CM5_CNRM-ALADIN63": ("CNRM / Météo-France (France)", 8)}


def fiche(source: str, modele: str) -> dict:
    """institut, resolution_km, resolution_donnees_km. Un modèle inconnu lève une erreur : on n'invente rien."""
    try:
        if source == "NEX_GDDP":
            return {"institut": INSTITUTS[NEX_INSTITUTION[modele]], "resolution_km": 25,
                    "resolution_donnees_km": 25}
        if source == "OPEN_METEO":
            institution, km = OPEN_METEO[modele]
            return {"institut": LIBELLES_PARTICULIERS.get((source, modele), INSTITUTS[institution]),
                    "resolution_km": km, "resolution_donnees_km": 10}
        if source == "DRIAS":
            institut, km = DRIAS[modele]
            return {"institut": institut, "resolution_km": km, "resolution_donnees_km": km}
    except KeyError:
        pass
    raise ValueError(f"Modèle sans fiche : {source} {modele} (compléter jimmy_data/catalogue_modeles.py)")
