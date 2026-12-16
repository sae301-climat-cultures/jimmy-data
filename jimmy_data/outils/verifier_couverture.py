"""T14 · Vérifie, pour chaque modèle, la dernière date réellement servie et le format de la réponse.

Usage : python -m jimmy_data.outils.verifier_couverture
Coût : 7 appels légers (moins de 2 semaines de données chacun).
"""
from jimmy_data.adaptateurs.openmeteo_client import ClientOpenMeteo, ErreurOpenMeteo, valider_reponse
from jimmy_data.adaptateurs.open_meteo import MODELES
from jimmy_data.outils._commun import charger_env, configurer_logs

LAT, LON = 48.54, 2.66        # Melun, comme au J1


def main() -> None:
    charger_env(); configurer_logs()
    client = ClientOpenMeteo.depuis_environnement()
    print(f"{'modèle':<16} {'format':<8} {'dernière date avec valeurs':<28} point renvoyé")
    for m in MODELES:
        try:
            r = client.serie_journaliere(LAT, LON, "2050-12-20", "2050-12-31", m)
            valider_reponse(r, m)
            d = r["daily"]
            cle = "temperature_2m_min" if "temperature_2m_min" in d else f"temperature_2m_min_{m}"
            avec_valeur = [t for t, v in zip(d["time"], d[cle]) if v is not None]
            derniere = avec_valeur[-1] if avec_valeur else "aucune en décembre 2050"
            print(f"{m:<16} {'OK':<8} {derniere:<28} {r['latitude']}, {r['longitude']}")
        except ErreurOpenMeteo as e:
            print(f"{m:<16} {'ÉCHEC':<8} {e}")


if __name__ == "__main__":
    main()
