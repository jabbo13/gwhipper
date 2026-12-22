# The gwhipper image. Build it from the top folder of the repository:
#   docker build --file docker/Dockerfile --tag gwhipper .
#
# Every starting point is pinned, so that each build begins from the same files.

FROM node:26-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS base
RUN apt-get update \
    && apt-get install --no-install-recommends -y python3 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS server
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/gwhipper
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/gwhipper ./gwhipper
RUN uv sync --locked --no-dev --no-editable

FROM base
RUN useradd --uid 10001 --user-group --create-home gwhipper \
    && install -d -o gwhipper -g gwhipper -m 0700 /config
COPY --from=server /opt/gwhipper /opt/gwhipper
COPY --from=web /web/dist /opt/gwhipper/web
COPY LICENSE /usr/share/doc/gwhipper/LICENSE
ENV PATH=/opt/gwhipper/bin:/usr/local/bin:/usr/bin:/bin \
    LANG=C.UTF-8 PYTHONUNBUFFERED=1 GWHIPPER_WEB_DIR=/opt/gwhipper/web
USER gwhipper
VOLUME /config
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=1s \
    CMD ["python3", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + (os.environ.get('GWHIPPER_PORT') or '8080') + '/api/health', timeout=4)"]
CMD ["gwhipper"]
