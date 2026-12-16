"""Jimmy-Data : service local de séries climatiques (architecture.md §3.4).

Toutes les sources passent par un adaptateur qui écrit des séries au format E1
(contratInterface.md §3) dans un stockage Parquet commun ; l'API les sert telles quelles.
"""
