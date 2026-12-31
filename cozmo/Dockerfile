FROM ubuntu:24.04

ARG COMPAGNON=d2611a10a90cf9bbd8595d779fa3096bf34bcdd9
ENV PATH=/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-venv network-manager iw iproute2 iputils-ping sudo ffmpeg \
      espeak-ng fonts-dejavu-core curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /app \
 && curl -fsSL "https://github.com/fclage/FCL.HA.CozmoAddon/archive/${COMPAGNON}.tar.gz" -o /tmp/compagnon.tgz \
 && tar xzf /tmp/compagnon.tgz -C /app --strip-components=1 \
 && rm /tmp/compagnon.tgz \
 && grep -qx 'pycozmo==0.8.0' /app/companion/requirements.txt \
 && sed -i 's/^pycozmo==0.8.0$/pycozmo==0.9.0/' /app/companion/requirements.txt \
 && python3 -m venv /venv \
 && pip install --no-cache-dir -r /app/companion/requirements.txt opencv-python-headless==5.1.0.95 websocket-client==1.9.2

# Dessin 3D de l'Atelier.
ARG THREE=0.170.0
ARG THREE_SHA256=4a608a355dcaba72e0e5383cdc814303f5b6060b43c238cdf6932dceb699238d
RUN curl -fsSL "https://registry.npmjs.org/three/-/three-${THREE}.tgz" -o /tmp/three.tgz \
 && echo "${THREE_SHA256}  /tmp/three.tgz" | sha256sum -c - \
 && mkdir -p /app/companion/static \
 && tar xzf /tmp/three.tgz -C /app/companion/static --strip-components=2 package/build/three.module.min.js \
 && tar xzf /tmp/three.tgz -C /app --transform='s,.*,LICENCE-three.txt,' package/LICENSE \
 && rm /tmp/three.tgz

COPY adapter.py demarrer.py /app/
COPY LICENCE-FCL.HA.CozmoAddon.txt /app/
COPY retour_socle.py cadence.py etiquette.py ecran.py numeros.py phrases.py details.py humeurs.py veille.py /app/companion/
COPY panneau/ /app/companion/static/
RUN python /app/adapter.py

WORKDIR /app
CMD ["python", "-u", "/app/demarrer.py"]

ARG BUILD_VERSION=dev
ARG BUILD_ARCH=aarch64
LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="app" io.hass.arch="${BUILD_ARCH}"
