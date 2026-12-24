# Home Assistant eklentisi. Bu klasör paketle.py ile oluşturulan paketin içinde "app" alt klasörüyle birlikte gelir.
FROM ghcr.io/home-assistant/base-python:3.13-alpine3.23

ARG BUILD_ARCH
ARG BUILD_VERSION

COPY app /opt/aile/app

# Veri /data içinde kalıcıdır ve Home Assistant yedeklerine girer.
ENV AILE_BUTCESI_DATA_DIR=/data \
    AILE_BUTCESI_PORT=8099 \
    AILE_BUTCESI_INGRESS_PROXY=172.30.32.2 \
    PYTHONUNBUFFERED=1

LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="app" io.hass.arch="${BUILD_ARCH}"

# with-contenv: s6 başlatıcısı ortam değişkenlerini (saat dilimi TZ dahil) kendiliğinden aktarmaz.
CMD ["/usr/bin/with-contenv", "python3", "-B", "/opt/aile/app/src/server/server.py"]
