# Ev sunucusunda servis olarak çalıştırmak için. Derleme bağlamı depo köküdür (compose.yaml bunu ayarlar).
FROM python:3.13-slim

LABEL org.opencontainers.image.title="Aile Bütçesi" org.opencontainers.image.version="1.15.0"

ENV AILE_BUTCESI_HOST=0.0.0.0 \
    AILE_BUTCESI_PORT=8765 \
    AILE_BUTCESI_DATA_DIR=/data \
    PYTHONUNBUFFERED=1

# Uygulama yetkisiz bir kullanıcıyla çalışır; yalnız veri klasörüne yazar.
RUN useradd --no-create-home --uid 10001 aile && mkdir /data && chown aile /data

# Yalnız Ayarlar'daki şifreleme için; sürüm ve özetler dosyada sabittir.
COPY app/requirements.txt /opt/aile/app/requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: --require-hashes -r /opt/aile/app/requirements.txt

COPY app/src /opt/aile/app/src
COPY app/migrations /opt/aile/app/migrations

USER aile
VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/session', timeout=3)"]
CMD ["python3", "-B", "/opt/aile/app/src/server/server.py"]
