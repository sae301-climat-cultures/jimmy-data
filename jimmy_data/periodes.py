"""Périodes de lecture (noteConception §2), recopiées de dim_horizon (sql/02_donnees_reference.sql).

À garder synchronisé avec la base : une période ajoutée là-bas doit l'être ici pour avoir son bilan E3.
"""
from __future__ import annotations

from datetime import date

HORIZONS: list[tuple[int, int]] = (
    [(2011, 2020), (2021, 2030), (2031, 2040), (2041, 2050)]          # décennales
    + [(1991, 2020), (2021, 2050)]                                     # trentenaires
    + [(a, a + 4) for a in range(2016, 2047, 5)]                       # quinquennales
)


def plage_periode(annee_debut: int, annee_fin: int) -> tuple[date, date]:
    """Plage de dates d'une période de campagnes : du 1er juillet précédent (semis d'automne) au 31 décembre."""
    return date(annee_debut - 1, 7, 1), date(annee_fin, 12, 31)


def libelle(annee_debut: int, annee_fin: int) -> str:
    return f"{annee_debut}-{annee_fin}"


def lire_libelle(texte: str) -> tuple[int, int]:
    """'2021-2050' → (2021, 2050), avec contrôle."""
    try:
        a, b = (int(x) for x in texte.split("-"))
    except ValueError:
        raise ValueError(f"Période attendue au format AAAA-AAAA : {texte!r}") from None
    if not (1951 <= a <= b <= 2100):
        raise ValueError(f"Période hors de 1951-2100 : {texte!r}")
    return a, b
