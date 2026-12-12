#!/bin/sh
# Start command of the image (/app/start.sh, the Dockerfile's CMD). The env variable APP
# selects the app: its directory /app/apps/$APP is the import root (gunicorn imports
# app:server from there; /app is on PYTHONPATH for the shared package core). Each app keeps
# its own gunicorn settings, below. There is no default: without APP, or with an unknown
# one, the container stops at once with a one-line message (exit code 2).
#
#   /app/start.sh            production settings (the image's CMD)
#   /app/start.sh --dev      development settings, with --reload (the dev stage's CMD)
#   /app/start.sh --print    print the gunicorn command instead of running it (image tests)
#   /app/start.sh --check-api
#                            check the app's API from its own settings: GET the metadata URL
#                            once (timeout 20 s), print "GET <url> -> <status>", exit 0 only on
#                            HTTP 200, otherwise print why and exit 1. Used by the deploy
#                            playbooks' post-checks (docker exec <container> /app/start.sh
#                            --check-api), so they need no paths or settings names of the apps.
#
# exec: gunicorn replaces this shell and is PID 1, so it gets docker's signals.
set -eu

mode=prod print=0 check=0
for a in "$@"; do
  case "$a" in
    --dev) mode=dev ;;
    --print) print=1 ;;
    --check-api) check=1 ;;
    *) echo "start.sh: unknown argument: $a (use --dev, --print or --check-api)" >&2; exit 2 ;;
  esac
done

case "${APP:-}" in
  nuki)
    # 4 sync workers (the API load of nuki is planned around them, roadmap R1/R2)
    prod="--workers 4 --timeout 120"
    # one worker and --timeout 0, so a breakpoint (ipdb) is not killed; gthread so an idle
    # browser connection does not block the single worker without nginx in front
    dev="--workers 1 --threads 4 --timeout 0 --reload"
    # settings from /app/secrets/.env.$APP_ENV; the URL ends in /api/v1
    api_url="from config import settings; url = settings.backend_api_base_url.rstrip('/') + '/metadata'" ;;
  tsp)
    # 2 gthread workers x 4 threads (I/O-bound: a Load mostly waits on the API). --preload:
    # a configuration error stops the master at once with the app's one-line message.
    prod="--workers 2 --worker-class gthread --threads 4 --timeout 120 --preload"
    dev="--workers 1 --timeout 0 --reload"
    # settings from the environment; the URL is the root above /api/v1
    api_url="import config; url = config.load().mdb_api_base_url.rstrip('/') + '/api/v1/metadata'" ;;
  "")
    echo "Configuration error: APP is not set; set APP=nuki or APP=tsp to select the app" >&2
    exit 2 ;;
  *)
    echo "Configuration error: APP=$APP is not an app of this image; set APP=nuki or APP=tsp" >&2
    exit 2 ;;
esac

cd "/app/apps/$APP"
if [ "$check" -eq 1 ]; then
  exec python -c "
import sys, urllib.request
url = '(settings not loaded)'
try:
    $api_url
    r = urllib.request.urlopen(url, timeout=20)
    print('GET', url, '->', r.status)
    sys.exit(0 if r.status == 200 else 1)
except Exception as e:
    print('check-api ($APP): GET', url, 'failed:', type(e).__name__, e, file=sys.stderr)
    sys.exit(1)
"
fi
if [ "$mode" = dev ]; then opts=$dev; else opts=$prod; fi
# shellcheck disable=SC2086  # word splitting of the options is intended
set -- gunicorn -b 0.0.0.0:8050 $opts app:server
if [ "$print" -eq 1 ]; then echo "$*"; exit 0; fi
exec "$@"
