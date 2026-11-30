# Image du service FLORA-Data : API locale (gunicorn) et outils d'import.
# Construite depuis la racine du dépôt : docker compose build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FLORA_DATA_DIR=/data
WORKDIR /srv

# rasterio (réserve utile des sols) a besoin d'expat, absent de l'image « slim »
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*

COPY flora_data/requirements.txt flora_data/requirements.txt
RUN pip install --no-cache-dir -r flora_data/requirements.txt

COPY flora_data ./flora_data

# Utilisateur sans privilèges ; les données sont montées dans /data
RUN useradd --system --uid 10001 flora && mkdir -p /data && chown flora /data
USER flora

EXPOSE 8200
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8200/sante')"
CMD ["gunicorn", "--bind", "0.0.0.0:8200", "--workers", "2", "--timeout", "120", "flora_data.api:app"]
