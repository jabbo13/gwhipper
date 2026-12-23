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

# Debian's whipper package is only installed for the programs that whipper needs,
# such as cd-paranoia and flac. The whipper that runs is the one built below.
# See docs/adr/0001-use-a-pinned-unreleased-whipper.md.
FROM base AS ripping
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        ca-certificates eject python3-packaging whipper \
    && rm -rf /var/lib/apt/lists/*

FROM ripping AS whipper
ARG WHIPPER_COMMIT=71251a0b86dcb623301f572689a8e2b0b95643ad
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        gcc git libc6-dev libsndfile1-dev python3-dev python3-pip \
        python3-setuptools python3-setuptools-scm python3-venv python3-wheel \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /opt/whipper
RUN echo "discid==1.4.2 --hash=sha256:0d4f854ce31ecef2bc978d6fbca624998a081c068cac8389a3656fff1a56ca32" > /tmp/requirements.txt \
    && /opt/whipper/bin/pip install --no-cache-dir --no-deps --require-hashes -r /tmp/requirements.txt
# The full history is needed because whipper works out its version from it.
RUN git clone --quiet https://github.com/whipper-team/whipper.git /src \
    && git -C /src checkout --quiet "$WHIPPER_COMMIT" \
    && /opt/whipper/bin/pip install --no-cache-dir --no-deps --no-build-isolation /src \
    && echo "whipper, without changes: https://github.com/whipper-team/whipper/tree/$WHIPPER_COMMIT" > /opt/whipper/SOURCE

FROM base AS server
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/gwhipper
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/gwhipper ./gwhipper
RUN uv sync --locked --no-dev --no-editable

FROM ripping
LABEL org.opencontainers.image.title="gwhipper" \
    org.opencontainers.image.description="Guided Whipper, an unofficial web interface for the whipper CD ripper" \
    org.opencontainers.image.source="https://github.com/jabbo13/gwhipper" \
    org.opencontainers.image.licenses="GPL-3.0-or-later"
# Anyone may write to /config, because people choose which user gwhipper runs as.
# Its database can only be read by that user.
RUN useradd --uid 1000 --user-group --create-home gwhipper \
    && install -d -o gwhipper -g gwhipper /output \
    && install -d -m 1777 /config
COPY --from=whipper /opt/whipper /opt/whipper
RUN ln -s /opt/whipper/bin/whipper /usr/local/bin/whipper
COPY --from=server /opt/gwhipper /opt/gwhipper
COPY --from=web /web/dist /opt/gwhipper/web
COPY LICENSE /usr/share/doc/gwhipper/LICENSE
ENV PATH=/opt/gwhipper/bin:/usr/local/bin:/usr/bin:/bin \
    LANG=C.UTF-8 PYTHONUNBUFFERED=1 GWHIPPER_WEB_DIR=/opt/gwhipper/web
USER gwhipper
VOLUME /config /output
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=1s \
    CMD ["python3", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + (os.environ.get('GWHIPPER_PORT') or '8080') + '/api/health', timeout=4)"]
CMD ["gwhipper"]
