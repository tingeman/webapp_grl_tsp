# webapp_grl_tsp: the GRL TSP Dash app, served under /app/tsp/ by gunicorn on port 8050.
#
# Base image: python 3.13.18-slim, pinned by digest (index digest, multi-arch), as of
# 2026-11-09, the same as webapp_nuki. build_image.sh builds without --build-arg, so this
# default is what releases use. It must equal TSP_PYTHON_IMAGE in compose.pins.env
# (tests/run.sh checks that). To update: docker buildx imagetools inspect python:3.13-slim,
# change both, then recompile the lock files with scripts/compile_lock.py (see README).
#
# Stages: runtime (the production image), dev (runtime + IPython/ipdb, gunicorn --reload),
# prod (= runtime). build_image.sh runs a plain docker build (no --target), which builds the
# LAST stage, so prod must stay last: a release never contains the dev tools. Development:
# docker build --target dev, or compose.develop.yml (build target dev).
ARG PYTHON_IMAGE=python:3.13.18-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90
FROM ${PYTHON_IMAGE} AS runtime

# The app's user: tsp, uid/gid 30001 (nuki's plotly is 30000). No sudo, no extra OS
# packages: every Python dependency installs from a wheel.
ARG USERNAME=tsp
ARG USER_UID=30001
ARG USER_GID=$USER_UID
RUN groupadd --gid $USER_GID $USERNAME \
    && useradd --uid $USER_UID --gid $USER_GID --create-home --shell /bin/bash $USERNAME \
    && mkdir -p /app \
    && chown $USER_UID:$USER_GID /app

ENV PYTHONUNBUFFERED=1

# Install the python packages from the hash lock (written by scripts/compile_lock.py from
# app/requirements.in). Before COPY ./app, so a code change does not reinstall packages.
COPY ./app/requirements.txt /tmp/requirements.txt
RUN set -ex && \
    pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt

USER $USERNAME
WORKDIR /app
COPY --chown=$USER_UID:$USER_GID ./app /app/

EXPOSE 8050
# The Dash index page, served by the app itself (no API call), checked with the image's own
# python (the image has no curl). --start-interval makes a fresh container healthy within
# seconds of gunicorn being ready (docker compose up --wait).
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8050/app/tsp/', timeout=8)"]
# Two gthread workers with 4 threads each (8 requests at once). The app is I/O-bound: a Load
# mostly waits on the monitoring_db API. Sync workers serve one request each, so two slow
# loads blocked page loads, dropdown callbacks and the healthcheck. In gthread --timeout only
# detects a hung worker (its heartbeat comes from the main thread); how long a request may
# take is bounded by MDB_API_TIMEOUT_S per API request.
# --preload: the master imports app.py once before forking the workers. A configuration
# error (app.py exits with code 4) then stops gunicorn at once with the one-line message,
# instead of every worker failing and gunicorn halting with its own traceback.
CMD ["gunicorn", "-b", "0.0.0.0:8050", "--workers", "2", "--worker-class", "gthread", "--threads", "4", "--timeout", "120", "--preload", "app:server"]


# ---- dev: runtime + the dev tools (app/requirements-dev.txt), auto-reload -----------------
# For local development only (compose.develop.yml mounts ./app over /app). The dev lock is
# compiled with requirements.txt as constraint, so it only adds packages and never changes
# a production version.
FROM runtime AS dev
USER root
COPY ./app/requirements-dev.txt /tmp/requirements-dev.txt
RUN set -ex && \
    pip install --no-cache-dir --require-hashes -r /tmp/requirements-dev.txt && \
    rm /tmp/requirements-dev.txt
USER tsp
# --reload: restart the worker when a .py file changes (polling, works on bind mounts from
# Windows). One worker and --timeout 0, so a breakpoint (ipdb) is not killed by the
# worker timeout; attach to it with docker attach <container>.
CMD ["gunicorn", "-b", "0.0.0.0:8050", "--workers", "1", "--timeout", "0", "--reload", "app:server"]


# ---- prod: the release image. Must be the LAST stage (see the top of this file). ----------
FROM runtime AS prod
