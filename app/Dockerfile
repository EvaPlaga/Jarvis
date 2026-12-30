# Wird von Home Assistant direkt auf dem Pi gebaut.
FROM tailscale/tailscale:v1.106.6 AS tailscale

FROM python:3.13-slim
COPY --from=tailscale /usr/local/bin/tailscale /usr/local/bin/tailscaled /usr/local/bin/
WORKDIR /app
COPY requirements.txt requirements-stimme.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-stimme.txt
COPY . .
ARG BUILD_VERSION=dev
ARG BUILD_ARCH=aarch64
LABEL io.hass.type="app" io.hass.version="$BUILD_VERSION" io.hass.arch="$BUILD_ARCH"
CMD ["sh", "run.sh"]
