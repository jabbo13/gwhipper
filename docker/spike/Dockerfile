# Milestone 1 test image. It answers one question: can whipper rip as a normal
# user, in a container with no special privileges? It is not the gwhipper app.
#
# It holds two versions of whipper so they can be compared:
#   whipper-release  0.10.0, as packaged and patched by Debian
#   whipper-dev      whipper's unreleased code at the exact commit below

# Debian 13 (trixie), pinned so that every build starts from the same files.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS base
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        ca-certificates python3 python3-packaging whipper \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
ARG WHIPPER_COMMIT=71251a0b86dcb623301f572689a8e2b0b95643ad
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        gcc git libc6-dev libsndfile1-dev python3-dev python3-pip \
        python3-setuptools python3-setuptools-scm python3-venv python3-wheel \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /opt/whipper-dev
RUN echo "discid==1.4.2 --hash=sha256:0d4f854ce31ecef2bc978d6fbca624998a081c068cac8389a3656fff1a56ca32" > /tmp/requirements.txt \
    && /opt/whipper-dev/bin/pip install --no-cache-dir --no-deps --require-hashes -r /tmp/requirements.txt
# The full history is needed because whipper works out its version from it.
RUN git clone --quiet https://github.com/whipper-team/whipper.git /src \
    && git -C /src checkout --quiet "$WHIPPER_COMMIT" \
    && /opt/whipper-dev/bin/pip install --no-cache-dir --no-deps --no-build-isolation /src

FROM base
COPY --from=build /opt/whipper-dev /opt/whipper-dev
RUN ln -s /usr/bin/whipper /usr/local/bin/whipper-release \
    && ln -s /opt/whipper-dev/bin/whipper /usr/local/bin/whipper-dev \
    && useradd --uid 10001 --user-group --create-home gwhipper \
    && install -d -o gwhipper -g gwhipper /output
ENV LANG=C.UTF-8 PYTHONIOENCODING=utf-8 HOME=/home/gwhipper
COPY smoke-test.sh /usr/local/bin/smoke-test
RUN chmod 0755 /usr/local/bin/smoke-test
USER gwhipper
WORKDIR /output
CMD ["sleep", "infinity"]
