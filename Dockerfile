# Image du service Jimmy-Data : API locale (gunicorn) et outils d'import.
# Construite depuis la racine du dépôt : docker compose build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 JIMMY_DATA_DIR=/data
WORKDIR /srv

# rasterio (réserve utile des sols) a besoin d'expat, absent de l'image « slim »
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*

COPY jimmy_data/requirements.txt jimmy_data/requirements.txt
RUN pip install --no-cache-dir -r jimmy_data/requirements.txt

COPY jimmy_data ./jimmy_data

# Utilisateur sans privilèges ; les données sont montées dans /data
RUN useradd --system --uid 10001 jimmy && mkdir -p /data && chown jimmy /data
USER jimmy

EXPOSE 8200
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8200/sante')"
CMD ["gunicorn", "--bind", "0.0.0.0:8200", "--workers", "2", "--timeout", "120", "jimmy_data.api:app"]
