# RITA STUDIO — multi-stage Docker image
# - Hosted production (`app.rita.studio`): `docker build .` (default target: hosted)
# - Self-hosted single-user: `docker build --target local .`
FROM python:3.12-slim AS local

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core fonts-wqy-microhei \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 rita

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /data && chown -R rita:rita /data

USER rita
ENV HOST=0.0.0.0 \
    PORT=8787 \
    DATA_DIR=/data \
    OH_DEFAULT_PROVIDER=muapi \
    OH_BASE_PATH=

VOLUME /data
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health', timeout=3)" || exit 1

CMD ["python", "app.py"]


FROM local AS hosted
ENV OH_HOSTED=1 \
    OH_BASE_PATH=
