# One image for the apps in apps/ (nuki: /app/nuki/, tsp: /app/tsp/). The env variable APP
# (nuki or tsp, no default) selects the app a container runs: /app/start.sh starts gunicorn in
# /app/apps/$APP with that app's settings, and the HEALTHCHECK requests /app/$APP/.
# The apps read their settings only from environment variables (MDB_API_*, NUKI_*, TSP_*,
# LOG_LEVEL; templates webapp_nuki.env.example, webapp_grl_tsp.env.example); the image holds
# no env file and no secrets folder.
#
# Base image: python 3.13.18-slim, pinned by digest (index digest, multi-arch), as of
# 2026-11-09. build_image.sh builds without --build-arg, so this default is what releases
# use. It must equal WEBAPP_PYTHON_IMAGE in compose.pins.env (tests/run.sh checks that).
# To update: docker buildx imagetools inspect python:3.13-slim, change both, then recompile
# the lock files with scripts/compile_lock.py (see README).
#
# Stages: runtime (the production image), dev (runtime + IPython/ipdb, gunicorn --reload),
# prod (= runtime). build_image.sh runs a plain docker build (no --target), which builds the
# LAST stage, so prod must stay last: a release never contains the dev tools. Development:
# docker build --target dev, or compose.develop.yml (build target dev).
ARG PYTHON_IMAGE=python:3.13.18-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90
FROM ${PYTHON_IMAGE} AS runtime

# The apps' user: webapp, uid/gid 30000 (before the merge: plotly 30000 for nuki, tsp 30001)
ARG USERNAME=webapp
ARG USER_UID=30000
ARG USER_GID=$USER_UID
RUN groupadd --gid $USER_GID $USERNAME \
    && useradd --uid $USER_UID --gid $USER_GID --create-home --shell /bin/bash $USERNAME

# Set the default user
USER root

# Install packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    unixodbc \
    locales \
    gnupg2 \
    bash \
    nano \
    git \
    net-tools \
    mc \
    pkg-config \
    gdal-bin libgdal-dev \
    build-essential \
    gcc \
    postgresql-client \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Configure and generate the en_US.UTF-8 locale
RUN sed -i -e 's/# en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen && \
    dpkg-reconfigure --frontend=noninteractive locales && \
    update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8 LANGUAGE=en_US.UTF-8 && \
    echo 'LC_ALL="en_US.UTF-8"' >> /etc/default/locale && \
    echo 'LANG="en_US.UTF-8"' >> /etc/default/locale && \
    echo 'LANGUAGE="en_US.UTF-8"' >> /etc/default/locale

# No sudo in the release image: the app user cannot become root (the dev stage adds it).

# Project directories. No secrets folder: the apps read their settings (API token included)
# only from the environment (core/settings.py), which the deployment sets with env_file.
RUN mkdir -p /app /app/logs \
    && chown $USER_UID:$USER_GID /app /app/logs \
    && chmod -R 755 /app /app/logs

# /app on the path: the shared package core imports from both apps (each app's own modules
# import from its directory, the working directory of gunicorn). Unbuffered: log lines and
# prints reach docker logs at once.
ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

# Install the python packages from the hash lock (written by scripts/compile_lock.py from
# requirements/requirements.in). Before the code, so a code change does not reinstall them.
COPY  ./requirements/requirements.txt ./requirements.txt
RUN set -ex && \
    pip install --no-cache-dir --require-hashes -r ./requirements.txt

# Copy app files to image
USER $USERNAME

WORKDIR /app

COPY --chown=$USER_UID:$USER_GID ./core /app/core/
COPY --chown=$USER_UID:$USER_GID ./apps /app/apps/
COPY --chown=$USER_UID:$USER_GID ./scripts/start.sh /app/start.sh
RUN chmod 755 /app/start.sh

# Set up entrypoint etc
EXPOSE 8050
# The Dash index page of the app (/app/$APP/), served by the app itself (no backend API
# call), checked with the image's own python (the image has no curl). --start-interval makes
# a fresh container healthy within seconds of gunicorn being ready (docker compose up --wait).
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:8050/app/%s/' % os.environ['APP'], timeout=8)"]
# gunicorn with the settings of the app APP (scripts/start.sh), as PID 1 (exec)
CMD ["/app/start.sh"]


# ---- dev: runtime + the dev tools (requirements/requirements-dev.txt), auto-reload -------
# For local development only. The dev lock is compiled with requirements.txt as constraint,
# so it only adds packages and never changes a production version.
FROM runtime AS dev
USER root
# sudo without password for the app user, in the dev stage only (never in prod)
RUN apt-get update && apt-get install -y --no-install-recommends sudo \
    && rm -rf /var/lib/apt/lists/* \
    && usermod -aG sudo webapp \
    && echo "webapp ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/webapp \
    && chmod 440 /etc/sudoers.d/webapp
COPY ./requirements/requirements-dev.txt /tmp/requirements-dev.txt
RUN set -ex && \
    pip install --no-cache-dir --require-hashes -r /tmp/requirements-dev.txt && \
    rm /tmp/requirements-dev.txt
USER webapp
# --dev: one worker, --timeout 0 (a breakpoint is not killed), --reload (restart the worker
# when a .py file changes; polling, works on bind mounts from Windows). Per app: see
# scripts/start.sh. Attach to ipdb with docker attach <container>.
CMD ["/app/start.sh", "--dev"]


# ---- prod: the release image. Must be the LAST stage (see the top of this file). ----------
FROM runtime AS prod
