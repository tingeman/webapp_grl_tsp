#!/bin/bash
# Tests of the image of the apps in apps/ (nuki and tsp, one image, the env variable APP
# selects the app). Run on the workstation with the docker CLI against a built image, from
# the repository root:
#
#   docker build -t webapp_grl_tsp:local .
#   bash tests/run.sh webapp_grl_tsp:local
#
# The release build (dtu_sus_web_server scripts/build_image.sh) runs the same command in the
# checkout of the release ref and writes no bundle unless it exits 0. Works under bash on
# Linux and WSL, and from Git Bash on Windows (Docker Desktop).
#
# Test names start with the app ("nuki:", "tsp:"), with "core:" for the unit tests of the
# shared package core/, or with "image:" for checks of the image as a whole. Layers, per app:
#
# * unit tests (tests/<app>/unit/test_*.py, names "<app>:unit: <module>: <description>"),
#   with the standard library's unittest. All of an app's unit tests run in ONE container of
#   the image (--network none, as the image's user) through tests/<app>/unit/run_unit.py,
#   which prints one PASS/FAIL line per test ("unit: ..."; this script adds the app prefix).
#   nuki: the pages (apps/nuki/v2/, tabpage.py) against the stub API tests/nuki/fake_api.py
#   (fixtures in tests/nuki/fixtures/), its MDB_API_* settings set with -e (no env file).
#   tsp: its modules and callbacks against tests/tsp/fake_api.py (driven through
#   tests/tsp/dash_page.py), MDB_API_BASE_URL set to an unreachable dummy.
#   core ("core:unit: ..."): the shared package core/ (imported as core.<module> from /app),
#   the same way (tests/core/unit/run_unit.py), without app settings; the recorded payloads
#   it needs are read from tests/tsp/fixtures/.
# * image checks ("<app>:image: ..."), in one container per app with APP=<app>: the user is
#   webapp (uid/gid 30000), pip check passes, the app's packages and its app module import,
#   the dev tools (IPython, ipdb) and sudo are not available, and /app/start.sh would run gunicorn
#   with that app's settings and without --reload. Checks of the image as a whole
#   ("image: ..."): its command is /app/start.sh (no --reload), its HEALTHCHECK requests
#   /app/$APP/ with python, the Dockerfile's ARG PYTHON_IMAGE default is WEBAPP_PYTHON_IMAGE
#   of compose.pins.env (by digest), its stages are runtime, dev, prod (prod last, so a plain
#   docker build builds it), and a container without APP or with an unknown APP stops at
#   once with a one-line message and a non-zero exit code.
# * smoke tests ("<app>:smoke: ...", marked slow): per app, its stub API (run with the image's
#   python, network alias mdb-api) and the image started with its own command and APP=<app>
#   on a private --internal network, the backend in the production URL form. It must become
#   healthy (its own HEALTHCHECK), run gunicorn as PID 1 with uid 30000 and without
#   --reload, and pass the app's HTTP checks (tests/<app>/smoke_check.py, run in the
#   container): nuki /app/nuki/, /app/nuki/v3/, the redirects from /app/nuki/v2/, the
#   callbacks and the Excel download; tsp: the previous version /app/tsp/v1/ (its page, the
#   redirect from /app/tsp/v1, the Load and raw-mode callbacks, concurrent Loads), the tab page
#   /app/tsp/ (the page, a ?n= link through its load callback). Also per app: a container
#   with a bad configuration (tsp: no MDB_API_BASE_URL; nuki: only the old name
#   BACKEND_API_BASE_URL) stops with a one-line configuration error.
#
# Nothing leaves the workstation: no real API or secrets are used. All containers have
# names starting with a unique prefix and are removed at the end, together with the
# networks and the temporary directory. Nothing else is touched. Each test prints
# "PASS: <name>" or "FAIL: <name>: <reason>". The last line is "ALL <n> TESTS PASSED"
# (exit 0) or "<m> OF <n> TESTS FAILED" (exit 1). Usage errors exit 2.
#
# Selecting tests, for quicker runs while working on a change:
#
#   TEST_FILTER='^nuki:unit:' bash tests/run.sh webapp_grl_tsp:local   # nuki's unit tests
#   TEST_FILTER='^tsp:' bash tests/run.sh webapp_grl_tsp:local         # everything of tsp
#   TEST_FILTER='^core:' bash tests/run.sh webapp_grl_tsp:local        # the shared package core
#   TEST_FILTER='image' bash tests/run.sh webapp_grl_tsp:local         # names matching (grep -E)
#   bash tests/run.sh --quick webapp_grl_tsp:local                     # skip the slow (smoke) tests
#
# TEST_FILTER is an extended regular expression matched against the test names (as printed
# after "PASS: "); only matching tests run. --quick (before or after the image) skips the
# tests marked slow. A setup runs only if a selected test needs it. Skipped tests are counted
# in a "SKIPPED: <k> test(s)" line; a selection without any test is an error (exit 2). The
# full suite (no TEST_FILTER, no --quick) is what the release build runs.
#
# Testing the checkout's code without rebuilding: APP_SRC=<checkout root> (e.g. APP_SRC=.)
# copies its apps/ and core/ over /app/apps and /app/core in the unit and smoke containers
# before they start, so a code change is tested in seconds (the image checks always test the
# image's own code). Rebuild when requirements/, scripts/start.sh or the Dockerfile change.
#
#   APP_SRC=. TEST_FILTER='^nuki:unit:' bash tests/run.sh webapp_grl_tsp:local
# shellcheck disable=SC2329  # test functions are called indirectly through run_test
set -euo pipefail

usage() { echo "Usage: [TEST_FILTER=<regex>] [APP_SRC=<checkout root>] $0 [--quick] <image>" >&2; exit 2; }
IMAGE="" QUICK=0
for a in "$@"; do
  case "$a" in
    --quick) QUICK=1 ;;
    -*) usage ;;
    *) [ -z "$IMAGE" ] || usage; IMAGE="$a" ;;
  esac
done
[ -n "$IMAGE" ] || usage
TEST_FILTER="${TEST_FILTER:-}"
# grep exits 2 on an invalid expression
rc=0; printf '' | grep -Eq -- "$TEST_FILTER" || rc=$?
[ "$rc" -le 1 ] || { echo "invalid TEST_FILTER: $TEST_FILTER" >&2; exit 2; }
command -v docker >/dev/null || { echo "docker not found" >&2; exit 2; }
docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "image not found: $IMAGE" >&2; exit 2; }

APPS=(nuki tsp)
UNIT_SUITES=(core "${APPS[@]}")   # tests/<suite>/unit/: the shared package core, then the apps
TESTS_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$TESTS_DIR/.." && pwd)"
for f in nuki/fake_api.py nuki/smoke_check.py nuki/unit/run_unit.py nuki/fixtures/metadata.json \
  nuki/fixtures/measurements_v2.json tsp/smoke_check.py tsp/dash_page.py tsp/fake_api.py \
  tsp/fixtures/metadata.json tsp/fixtures/metadata_v2.json tsp/unit/run_unit.py tsp/unit/support.py \
  core/unit/run_unit.py core/unit/support.py core/tabpage_browser.py; do
  [ -f "$TESTS_DIR/$f" ] || { echo "missing $TESTS_DIR/$f" >&2; exit 2; }
done
APP_SRC="${APP_SRC:-}"
if [ -n "$APP_SRC" ]; then
  for f in apps/nuki/app.py apps/tsp/app.py core/__init__.py; do
    [ -f "$APP_SRC/$f" ] || { echo "APP_SRC=$APP_SRC has no $f (give the checkout root, e.g. APP_SRC=.)" >&2; exit 2; }
  done
  APP_SRC="$(cd "$APP_SRC" && pwd)"
fi

# Git Bash: keep container paths (/app/...) as they are, and give docker Windows paths for
# the host side of bind mounts (see hp below).
export MSYS_NO_PATHCONV=1

PFX="webapp-test-$$"
T="$(mktemp -d "${TMPDIR:-/tmp}/webapp-test.XXXXXX")"
chmod 0755 "$T"

# Host path for a bind mount: unchanged on Linux/WSL, C:/... form under Git Bash
hp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s\n' "$1"; fi; }

cleanup() {
  local rc=$?
  trap - EXIT
  local ids app
  ids="$(docker ps -aq --filter "name=${PFX}-" 2>/dev/null || true)"
  # shellcheck disable=SC2086  # word splitting of the id list is intended
  [ -z "$ids" ] || docker rm -f $ids >/dev/null 2>&1 || true
  for app in "${APPS[@]}"; do docker network rm "$PFX-net-$app" >/dev/null 2>&1 || true; done
  [ ! -d "$T" ] || rm -rf "$T" 2>/dev/null || echo "WARNING: could not remove $T" >&2
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# ---- the apps' settings ----------------------------------------------------------------
# nuki: its settings in the environment (config.py, core/settings.py), as compose's env_file:
# passes them in production. No real values: the backend is the stub API (alias mdb-api) in
# the production URL form (the root, without /api/v1).
NUKI_ENV=(-e MDB_API_BASE_URL=http://mdb-api:8099/mdb -e MDB_API_TIMEOUT_S=10 -e MDB_API_MAX_RETRIES=0)
# tsp: an API that does not exist (".invalid" never resolves), in the production URL form,
# for the unit and image containers (the tests that call an API use the fake one); the smoke
# app uses the fake API container (alias mdb-api).
TSP_ENV=(-e MDB_API_BASE_URL=http://mdb-api.invalid/mdb -e MDB_API_TIMEOUT_S=5)
TSP_SMOKE_ENV=(-e MDB_API_BASE_URL=http://mdb-api:8099/mdb -e MDB_API_TIMEOUT_S=10)

app_env() {   # app_env <app> [smoke]: prints the docker run options, one per line
  case "$1:${2:-}" in
    nuki:*) printf '%s\n' "${NUKI_ENV[@]}" ;;
    tsp:smoke) printf '%s\n' "${TSP_SMOKE_ENV[@]}" ;;
    tsp:) printf '%s\n' "${TSP_ENV[@]}" ;;
  esac
}

# With APP_SRC: mount it and copy its apps/ and core/ over /app (as the image's user, who
# owns /app) first. secrets/ is left out: older dev compose files created apps/nuki/secrets
# in the checkout as a mount point (root-owned, may hold an env file), which can still be
# there; the image has no secrets folder.
SRC_MOUNT=() SRC_WRAP=()
if [ -n "$APP_SRC" ]; then
  SRC_MOUNT=(-v "$(hp "$APP_SRC"):/appsrc:ro")
  SRC_WRAP=(sh -c 'tar -C /appsrc --exclude=secrets --exclude=__pycache__ -cf - apps core | tar -C /app -xf - && exec "$@"' sh)
fi

# ---- helpers -------------------------------------------------------------------------

fail_t() { echo "$*"; exit 1; }                       # fail the current test (runs in a subshell)
expect() { [ "$2" = "$3" ] || fail_t "$1: expected [$3], got [$2]"; }
contains() { case "$2" in *"$3"*) ;; *) fail_t "$1: output does not contain [$3]: $2" ;; esac; }
lacks() { case "$2" in *"$3"*) fail_t "$1: output contains [$3]: $(printf '%s\n' "$2" | grep -F -m3 -- "$3")" ;; esac; }

wait_until() {   # wait_until <tries> <cmd...>: run cmd every 0.5 s until it succeeds
  local n=$1; shift
  while [ "$n" -gt 0 ]; do "$@" >/dev/null 2>&1 && return 0; sleep 0.5; n=$((n - 1)); done
  return 1
}

# Several checks share one container: its script runs commands with emit (EMIT), which
# prints "<key>.rc <exit code>" and "<key>.out <line>" for every line of the command's
# output. facts <group> <output> stores them in F: F[<group>.<key>.rc] is the exit code,
# F[<group>.<key>.out] the output lines. F[<group>] holds the whole output, for messages.
EMIT='emit() { k=$1; shift; o="$("$@" 2>&1)"; r=$?; echo "$k.rc $r"; [ -z "$o" ] || printf "%s\n" "$o" | sed "s/^/$k.out /"; }'
declare -A F=()
facts() {   # facts <group> <output>
  local line k v
  F[$1]="$2"
  while IFS= read -r line; do
    k="$1.${line%% *}" v="${line#* }"
    [ "$line" != "${line%% *}" ] || v=""
    case "$k" in
      *.out) F[$k]="${F[$k]:+${F[$k]}$'\n'}$v" ;;
      *) F[$k]="$v" ;;
    esac
  done < <(printf '%s\n' "$2")   # not <<<: Git Bash hangs on a here-string over 64 KB
}

PASSED=0 FAILED=0
run_test() {   # run_test <name> <function> [args...]
  local name="$1" fn="$2"; shift 2
  local out rc=0
  out="$($fn "$@" 2>&1)" || rc=$?
  if [ "$rc" -eq 0 ]; then
    PASSED=$((PASSED + 1)); echo "PASS: $name"
  else
    FAILED=$((FAILED + 1)); echo "FAIL: $name: $(printf '%s' "$out" | head -n 12 | sed '2,$s/^/    /')"
  fi
}

# ---- unit tests ----------------------------------------------------------------------

# Names of the unit tests of a suite (core or an app), read from the test files:
# "unit: <module>: <docstring>", the names run_unit.py prints (it reports a test without a
# one-line docstring as failed). The test names are these with the prefix "<suite>:".
unit_names() {   # unit_names <suite>
  local f m
  for f in "$TESTS_DIR/$1"/unit/test_*.py; do
    [ -f "$f" ] || continue
    m="${f##*/test_}" m="${m%.py}"
    sed -n -e 's/\r$//' -e '/^    def test_/{n;s/\r$//;s/^ *"""\(.*\)"""$/unit: '"$m"': \1/p}' "$f"
  done
}

# The selected unit tests of a suite (core or an app) in one container; counts and prints
# their PASS/FAIL lines (with the suite prefix). A selected test without a result line
# counts as failed. core gets no app settings (app_env prints nothing for it).
run_unit() {   # run_unit <suite> <name without the suite prefix>...
  local app="$1"; shift
  local out rc=0 line name nl=$'\n' args=("$@") env=()
  mapfile -t env < <(app_env "$app")
  # every unit test selected: no names (run_unit.py then runs all), so the command line stays
  # short (Windows limits it to 32 KB, which the names of all the tests exceed)
  [ "$#" -ne "$(unit_names "$app" | wc -l)" ] || args=()
  out="$(docker run --rm --network none --name "$PFX-unit-$app" -e PYTHONDONTWRITEBYTECODE=1 ${env[@]+"${env[@]}"} \
    -v "$(hp "$TESTS_DIR"):/tests:ro" "${SRC_MOUNT[@]}" "$IMAGE" "${SRC_WRAP[@]}" \
    python "/tests/$app/unit/run_unit.py" ${args[@]+"${args[@]}"} 2>&1)" || rc=$?
  while IFS= read -r line; do
    case "$line" in
      "PASS: "*) PASSED=$((PASSED + 1)); echo "PASS: $app:${line#PASS: }" ;;
      "FAIL: "*) FAILED=$((FAILED + 1)); echo "FAIL: $app:${line#FAIL: }" ;;
      "    "*) echo "$line" ;;
    esac
  done < <(printf '%s\n' "$out")   # not <<<: Git Bash hangs on a here-string over 64 KB (the unit output)
  for name in "$@"; do
    case "$nl$out$nl" in
      *"${nl}PASS: $name$nl"* | *"${nl}FAIL: $name: "*) ;;
      *) FAILED=$((FAILED + 1))
         echo "FAIL: $app:$name: no result from the unit test container (exit code $rc)"
         printf '%s\n' "$out" | tail -n 5 | sed 's/^/    /' ;;
    esac
  done
}

# ---- image checks --------------------------------------------------------------------
# Per app, one container (as the image's user, --network none, APP=<app>) collects
# everything; the tests check their part of its output (F[img_<app>.*]), or the image's
# configuration (docker image inspect). The image's code, not APP_SRC: these tests are about
# the image. img_start runs the container in the background (started before the unit tests,
# so they run at the same time); img_setup waits for it and reads its output.

declare -A IMG_PID=()
IMPORTS_nuki="dash, dash_bootstrap_components, dash_ag_grid, plotly, pandas, flask, werkzeug, gunicorn, asgiref, requests, matplotlib, kaleido, openpyxl"
IMPORTS_tsp="dash, dash_bootstrap_components, plotly, pandas, numpy, flask, requests, gunicorn"
img_start() {   # img_start <app>
  local app="$1" imports env=()
  imports="IMPORTS_$app"
  mapfile -t env < <(app_env "$app")
  docker run --rm --network none --name "$PFX-img-$app" -e APP="$app" "${env[@]}" "$IMAGE" sh -c "$EMIT"'
    emit uid id -u
    emit gid id -g
    emit user id -un
    emit pipcheck python -m pip check
    emit imports python -c "import '"${!imports}"'"
    emit app sh -c "cd /app/apps/\$APP && python -c \"import app; print(type(app.server).__name__)\""
    emit core python -c "import core; print(core.__file__)"
    emit start /app/start.sh --print
    emit startdev /app/start.sh --dev --print
    emit checkapi /app/start.sh --check-api
    emit ipython python -c "import IPython"
    emit ipdb python -c "import ipdb"
    emit influx python -c "import influxdb_client"
    emit sudo sh -c "sudo -n true"
    emit groups id -Gn
    emit secdirs sh -c "for p in /app/secrets /app/apps/nuki/secrets; do if [ -e \$p ] || [ -L \$p ]; then echo \$p; fi; done"
  ' > "$T/img_$app.out" 2>&1 &
  IMG_PID[$app]=$!
}
img_setup() {   # img_setup <app>
  [ -n "${IMG_PID[$1]:-}" ] || img_start "$1"
  wait "${IMG_PID[$1]}" || true
  facts "img_$1" "$(cat "$T/img_$1.out" 2>/dev/null)"
}
img_nuki_setup() { img_setup nuki; }
img_tsp_setup() { img_setup tsp; }
need_img() { [ -n "${F[img_$1.uid.rc]:-}" ] || fail_t "the image check container did not run: ${F[img_$1]:-}"; }
inspect() { docker image inspect -f "$1" "$IMAGE"; }

t_user() {   # t_user <app>
  need_img "$1"
  expect "image user" "$(inspect '{{.Config.User}}')" "webapp"
  expect "uid of the image's user" "${F[img_$1.uid.out]:-}" "30000"
  expect "gid of the image's user" "${F[img_$1.gid.out]:-}" "30000"
  expect "name of the image's user" "${F[img_$1.user.out]:-}" "webapp"
}

t_pip_check() { need_img "$1"; expect "pip check (${F[img_$1.pipcheck.out]:-})" "${F[img_$1.pipcheck.rc]:-}" "0"; }
t_imports() { need_img "$1"; expect "imports (${F[img_$1.imports.out]:-})" "${F[img_$1.imports.rc]:-}" "0"; }
t_app_import() {
  need_img "$1"
  expect "import app in /app/apps/$1 (${F[img_$1.app.out]:-})" "${F[img_$1.app.rc]:-}" "0"
  contains "import app: type of app.server" "${F[img_$1.app.out]:-}" "Flask"
  expect "import core (${F[img_$1.core.out]:-})" "${F[img_$1.core.rc]:-}" "0"
  contains "import core" "${F[img_$1.core.out]:-}" "/app/core/__init__.py"
}
t_no_dev_tools() {
  need_img "$1"
  [ "${F[img_$1.ipython.rc]:-}" != 0 ] || fail_t "IPython is installed"
  [ "${F[img_$1.ipdb.rc]:-}" != 0 ] || fail_t "ipdb is installed"
}
t_no_sudo() {
  need_img "$1"
  [ "${F[img_$1.sudo.rc]:-}" != 0 ] || fail_t "the app user can run sudo without a password"
  case " ${F[img_$1.groups.out]:-} " in *" sudo "*) fail_t "the app user is in the group sudo: ${F[img_$1.groups.out]:-}" ;; esac
}
t_no_secret_dirs() {   # settings come from the environment only: no secrets folder, no link
  need_img "$1"
  expect "secrets folders in the image (exit code ${F[img_$1.secdirs.rc]:-})" "${F[img_$1.secdirs.out]:-}" ""
  expect "exit code of the secrets folder check" "${F[img_$1.secdirs.rc]:-}" "0"
}
t_no_influx() { need_img "$1"; [ "${F[img_$1.influx.rc]:-}" != 0 ] || fail_t "influxdb_client is installed"; }

# The gunicorn settings of each app (before the merge: the CMD of each app's own image)
START_nuki="gunicorn -b 0.0.0.0:8050 --workers 4 --timeout 120 app:server"
START_tsp="gunicorn -b 0.0.0.0:8050 --workers 2 --worker-class gthread --threads 4 --timeout 120 --preload app:server"
t_start() {   # t_start <app>
  local want="START_$1"
  need_img "$1"
  expect "/app/start.sh --print (rc)" "${F[img_$1.start.rc]:-}" "0"
  expect "/app/start.sh --print" "${F[img_$1.start.out]:-}" "${!want}"
  contains "/app/start.sh --dev --print" "${F[img_$1.startdev.out]:-}" "--reload"
}

# --check-api in the image container (--network none): the API cannot be reached, so it must
# fail, name the URL from the app's settings, and not print a traceback.
CHECKURL_nuki="http://mdb-api:8099/mdb/api/v1/metadata"
CHECKURL_tsp="http://mdb-api.invalid/mdb/api/v1/metadata"
t_check_api_down() {   # t_check_api_down <app>
  local want="CHECKURL_$1"
  need_img "$1"
  expect "/app/start.sh --check-api without network (rc)" "${F[img_$1.checkapi.rc]:-}" "1"
  contains "/app/start.sh --check-api without network" "${F[img_$1.checkapi.out]:-}" "check-api ($1): GET ${!want} failed:"
  lacks "/app/start.sh --check-api without network" "${F[img_$1.checkapi.out]:-}" "Traceback"
}

# --check-api in the smoke container, against the stub API: 200 from the metadata URL.
CHECKURL_SMOKE_nuki="http://mdb-api:8099/mdb/api/v1/metadata"
CHECKURL_SMOKE_tsp="http://mdb-api:8099/mdb/api/v1/metadata"
t_smoke_check_api() {   # t_smoke_check_api <app>
  local want="CHECKURL_SMOKE_$1"
  need_app "$1"
  expect "/app/start.sh --check-api (rc; ${F[app_$1.checkapi.out]:-})" "${F[app_$1.checkapi.rc]:-}" "0"
  expect "/app/start.sh --check-api" "${F[app_$1.checkapi.out]:-}" "GET ${!want} -> 200"
}

t_cmd() {
  local cmd
  cmd="$(inspect '{{json .Config.Cmd}}')"
  expect "image command" "$cmd" '["/app/start.sh"]'
  expect "entrypoint" "$(inspect '{{json .Config.Entrypoint}}')" "null"
  contains "image env" "$(inspect '{{json .Config.Env}}')" '"PYTHONPATH=/app"'
}

t_healthcheck() {
  local hc
  hc="$(inspect '{{if .Config.Healthcheck}}{{join .Config.Healthcheck.Test " "}}{{end}}')"
  contains "HEALTHCHECK" "$hc" "CMD python -c"
  contains "HEALTHCHECK" "$hc" "http://127.0.0.1:8050/app/%s/' % os.environ['APP']"
}

t_pin() {
  local df pins
  df="$(sed -n -e 's/\r$//' -e 's/^ARG PYTHON_IMAGE=//p' "$REPO_DIR/Dockerfile")"
  pins="$(sed -n -e 's/\r$//' -e 's/^WEBAPP_PYTHON_IMAGE=//p' "$REPO_DIR/compose.pins.env")"
  [ -n "$pins" ] || fail_t "no WEBAPP_PYTHON_IMAGE in compose.pins.env"
  case "$pins" in *@sha256:*) ;; *) fail_t "WEBAPP_PYTHON_IMAGE is not pinned by digest: $pins" ;; esac
  expect "Dockerfile ARG PYTHON_IMAGE vs compose.pins.env WEBAPP_PYTHON_IMAGE" "$df" "$pins"
  # The stages: only runtime uses the pinned base image, and prod (= runtime) is the last
  # stage, the one a plain docker build (build_image.sh) builds
  expect "Dockerfile FROM lines" "$(sed -n -e 's/\r$//' -e 's/^FROM //p' "$REPO_DIR/Dockerfile" | tr '\n' ';')" \
    '${PYTHON_IMAGE} AS runtime;runtime AS dev;runtime AS prod;'
}

# A container with the image's own command and no (or an unknown) APP stops by itself
t_bad_app() {   # t_bad_app <value of APP, "-" for none> <expected message>
  local out rc=0 env=()
  [ "$1" = - ] || env=(-e "APP=$1")
  out="$(docker run --rm --network none --name "$PFX-badapp" "${env[@]}" "$IMAGE" 2>&1)" || rc=$?
  [ "$rc" -ne 0 ] || fail_t "exit code 0: $out"
  contains "output" "$out" "${2//_/ }"
  expect "lines of output ($out)" "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" "1"
}

# ---- smoke tests ---------------------------------------------------------------------
# Per app: its stub API ("mdb-api" on a private --internal network, run with the image's
# python) and one app container with the image's own command, APP=<app> and its
# healthcheck. Facts in F[app_<app>.*]. Also one container per app with a bad configuration
# (--network none, facts in F[noconf_<app>.*]; it has stopped by the time the app is healthy):
# tsp without MDB_API_BASE_URL, nuki with only the old name BACKEND_API_BASE_URL.

SMOKE_CHECKS_nuki="index v3index redirects v2callback v2download"
SMOKE_CHECKS_tsp="index callback callback_raw concurrency tabs_index link"
smoke_setup() {   # smoke_setup <app>
  local app="$1" net="$PFX-net-$1" api="$PFX-api-$1" ctr="$PFX-app-$1" noconf="$PFX-noconf-$1"
  local cmd=() env=() checks="SMOKE_CHECKS_$1" script c
  mapfile -t env < <(app_env "$app" smoke)
  script="$EMIT"'
      emit pid1 sh -c "tr \"\\0\" \" \" < /proc/1/cmdline"
      emit pid1uid stat -c %u /proc/1
      emit checkapi /app/start.sh --check-api'
  for c in ${!checks}; do script="$script"$'\n'"      emit $c python /tests/$app/smoke_check.py $c"; done
  facts "app_$app" "$( (
    docker network create --internal "$net" >/dev/null || { echo "net.out could not create $net"; exit 0; }
    docker run -d --network "$net" --network-alias mdb-api --name "$api" \
      -v "$(hp "$TESTS_DIR"):/tests:ro" "$IMAGE" python -u "/tests/$app/fake_api.py" "/tests/$app/fixtures" 8099 >/dev/null \
      || echo "api.out could not start the stub API"
    # the image's own command (also behind the APP_SRC copy)
    if [ -n "$APP_SRC" ]; then mapfile -t cmd < <(inspect '{{range .Config.Cmd}}{{println .}}{{end}}' | sed '/^$/d'); fi
    noconf_env=()
    if [ "$app" = nuki ]; then noconf_env=(-e BACKEND_API_BASE_URL=http://mdb-api:8099/mdb/api/v1); fi
    docker run -d --network none --name "$noconf" -e APP="$app" "${noconf_env[@]}" "${SRC_MOUNT[@]}" "$IMAGE" \
      "${SRC_WRAP[@]}" "${cmd[@]}" >/dev/null || echo "noconf.out could not start"
    wait_until 40 sh -c "docker logs '$api' 2>&1 | grep -q 'listening'" \
      || echo "api.out stub API did not start: $(docker logs "$api" 2>&1 | tail -n 3)"
    docker run -d --network "$net" --name "$ctr" -e APP="$app" "${env[@]}" -v "$(hp "$TESTS_DIR"):/tests:ro" \
      "${SRC_MOUNT[@]}" "$IMAGE" "${SRC_WRAP[@]}" "${cmd[@]}" >/dev/null || { echo "start.out could not start"; exit 0; }
    SECONDS=0
    wait_until 240 sh -c "docker inspect -f '{{.State.Health.Status}} {{.State.Running}}' '$ctr' | grep -Eq '^healthy|false$'" || true
    echo "health.out $(docker inspect -f '{{.State.Health.Status}}' "$ctr")"
    echo "running.out $(docker inspect -f '{{.State.Running}}' "$ctr")"
    echo "secs.out $SECONDS"
    docker exec "$ctr" sh -c "$script" 2>&1 || true
    docker logs "$ctr" 2>&1 | sed 's/^/log.out /'
  ) 2>&1)"
  facts "noconf_$app" "$( (
    wait_until 60 sh -c "docker inspect -f '{{.State.Running}}' '$noconf' | grep -qx false" || true
    echo "running.out $(docker inspect -f '{{.State.Running}}' "$noconf")"
    echo "exit.out $(docker inspect -f '{{.State.ExitCode}}' "$noconf")"
    docker logs "$noconf" 2>&1 | sed 's/^/log.out /'
  ) 2>&1)"
}
smoke_nuki_setup() { smoke_setup nuki; }
smoke_tsp_setup() { smoke_setup tsp; }
need_app() { [ -n "${F[app_$1.health.out]:-}" ] || fail_t "the app container did not start: ${F[app_$1]:-}"; }

t_smoke_healthy() {   # t_smoke_healthy <app>
  need_app "$1"
  expect "health status after ${F[app_$1.secs.out]:-?} s (log: $(printf '%s\n' "${F[app_$1.log.out]:-}" | tail -n 5))" "${F[app_$1.health.out]:-}" "healthy"
  expect "running" "${F[app_$1.running.out]:-}" "true"
  contains "log" "${F[app_$1.log.out]:-}" "app.py loaded"
}

t_smoke_process() {   # t_smoke_process <app>
  local want="START_$1"
  need_app "$1"
  contains "PID 1" "${F[app_$1.pid1.out]:-}" "${!want}"
  lacks "PID 1" "${F[app_$1.pid1.out]:-}" "--reload"
  expect "uid of PID 1" "${F[app_$1.pid1uid.out]:-}" "30000"
}

t_smoke_check() {   # t_smoke_check <app> <check>: the check of tests/<app>/smoke_check.py
  need_app "$1"
  expect "$2 (${F[app_$1.$2.out]:-}${F[app_$1.api.out]:+; ${F[app_$1.api.out]}})" "${F[app_$1.$2.rc]:-}" "0"
}

t_smoke_log_nuki() {
  need_app nuki
  lacks "app log" "${F[app_nuki.log.out]:-}" "Traceback"
  lacks "app log" "${F[app_nuki.log.out]:-}" "An unknown error occurred"
  lacks "app log" "${F[app_nuki.log.out]:-}" "No data found"
}

t_smoke_log_tsp() {
  need_app tsp
  lacks "app log" "${F[app_tsp.log.out]:-}" "Traceback"
  lacks "app log" "${F[app_tsp.log.out]:-}" "ERROR"
}

NOCONF_tsp="Configuration error: MDB_API_BASE_URL is not set"
NOCONF_nuki="Configuration error: BACKEND_API_BASE_URL is no longer read: use MDB_API_BASE_URL (the root, without /api/v1); MDB_API_BASE_URL is not set"
t_smoke_noconf() {   # t_smoke_noconf <app>
  local want="NOCONF_$1" log="${F[noconf_$1.log.out]:-}"
  [ -n "${F[noconf_$1.running.out]:-}" ] || fail_t "the container with the bad configuration did not run: ${F[noconf_$1]:-}"
  expect "still running after 30 s (log: $(printf '%s\n' "$log" | tail -n 3))" "${F[noconf_$1.running.out]}" "false"
  [ "${F[noconf_$1.exit.out]:-0}" != 0 ] || fail_t "exit code 0"
  contains "log" "$log" "${!want}"
  lacks "log" "$log" "Traceback"
}

# ---- run -----------------------------------------------------------------------------
#   needs <setup>              the tests registered after it need <setup>_setup ("" for none)
#   add_test [--slow] <name> <function> [args...]   (--quick skips --slow tests; the
#                              arguments must not contain spaces)

T_NAMES=() T_CMDS=() T_NEEDS=() T_SLOW=() NEED=""
needs() { NEED="$1"; }
add_test() {
  local slow=0
  if [ "$1" = --slow ]; then slow=1; shift; fi
  T_NAMES+=("$1") T_CMDS+=("${*:2}") T_NEEDS+=("$NEED") T_SLOW+=("$slow")
}

SETUPS_DONE=" "
run_setup() {
  case "$SETUPS_DONE" in *" $1 "*) return 0 ;; esac
  "${1}_setup"
  SETUPS_DONE="$SETUPS_DONE$1 "
}

needs ""
for app in "${UNIT_SUITES[@]}"; do
  while IFS= read -r n; do add_test "$app:$n" UNIT "$app"; done < <(unit_names "$app")
done

needs ""
add_test "image: command is /app/start.sh (APP selects the app), no entrypoint, /app on PYTHONPATH" t_cmd
add_test "image: HEALTHCHECK requests /app/\$APP/ on :8050 with python" t_healthcheck
add_test "image: Dockerfile ARG PYTHON_IMAGE equals WEBAPP_PYTHON_IMAGE in compose.pins.env (digest), prod is the last stage" t_pin
add_test "image: without APP the container stops at once with a one-line message, exit code not 0" \
  t_bad_app - "Configuration_error:_APP_is_not_set"
add_test "image: with an unknown APP the container stops at once with a one-line message, exit code not 0" \
  t_bad_app nope "Configuration_error:_APP=nope_is_not_an_app_of_this_image"

needs img_nuki
add_test "nuki:image: runs as webapp, uid and gid 30000" t_user nuki
add_test "nuki:image: pip check passes" t_pip_check nuki
add_test "nuki:image: python packages import" t_imports nuki
add_test "nuki:image: app module imports from /app/apps/nuki and exposes the Flask server, core imports" t_app_import nuki
add_test "nuki:image: lacks the dev tools IPython and ipdb" t_no_dev_tools nuki
add_test "nuki:image: the app user cannot use sudo" t_no_sudo nuki
add_test "nuki:image: lacks the removed influxdb_client package" t_no_influx nuki
add_test "nuki:image: has no /app/secrets and no /app/apps/nuki/secrets" t_no_secret_dirs nuki
add_test "nuki:image: start.sh runs gunicorn on :8050 with 4 workers, timeout 120, without --reload" t_start nuki
add_test "nuki:image: start.sh --check-api without network fails with the metadata URL from MDB_API_BASE_URL, no traceback" t_check_api_down nuki

needs img_tsp
add_test "tsp:image: runs as webapp, uid and gid 30000" t_user tsp
add_test "tsp:image: pip check passes" t_pip_check tsp
add_test "tsp:image: python packages import" t_imports tsp
add_test "tsp:image: app module imports from /app/apps/tsp and exposes the Flask server, core imports" t_app_import tsp
add_test "tsp:image: lacks the dev tools IPython and ipdb" t_no_dev_tools tsp
add_test "tsp:image: the app user cannot use sudo" t_no_sudo tsp
add_test "tsp:image: has no /app/secrets and no /app/apps/nuki/secrets" t_no_secret_dirs tsp
add_test "tsp:image: start.sh runs gunicorn on :8050 with 2 gthread workers x 4 threads, timeout 120, --preload, without --reload" t_start tsp
add_test "tsp:image: start.sh --check-api without network fails with the metadata URL from MDB_API_BASE_URL, no traceback" t_check_api_down tsp

needs smoke_nuki
add_test --slow "nuki:smoke: app starts with its settings in the environment and becomes healthy" t_smoke_healthy nuki
add_test --slow "nuki:smoke: gunicorn is PID 1 as uid 30000, with the nuki settings, without --reload" t_smoke_process nuki
add_test --slow "nuki:smoke: GET /app/nuki/ returns 200 with the Dash page" t_smoke_check nuki index
add_test --slow "nuki:smoke: GET /app/nuki/v3/ returns 200 with the v3 Dash page" t_smoke_check nuki v3index
add_test --slow "nuki:smoke: /app/nuki/v2/... answers 301 to /app/nuki/..., the review page is served at /app/nuki/v0p1-review/" t_smoke_check nuki redirects
add_test --slow "nuki:smoke: page callbacks return the masts, loggers, period, Daily and Full figures and a zoom patch from the stub API data" t_smoke_check nuki v2callback
add_test --slow "nuki:smoke: download of Mast 6, All loggers, returns an xlsx that opens with the Info, full and daily sheets" t_smoke_check nuki v2download
add_test --slow "nuki:smoke: start.sh --check-api (the deploy post-check) gets 200 from the stub API's metadata" t_smoke_check_api nuki
add_test --slow "nuki:smoke: app log has no traceback or data error" t_smoke_log_nuki
add_test --slow "nuki:smoke: with only the old BACKEND_API_BASE_URL the app stops with a one-line configuration error naming both variables" t_smoke_noconf nuki

needs smoke_tsp
add_test --slow "tsp:smoke: app with the fake API starts and becomes healthy" t_smoke_healthy tsp
add_test --slow "tsp:smoke: gunicorn is PID 1 as uid 30000, with the tsp settings, without --reload" t_smoke_process tsp
add_test --slow "tsp:smoke: GET /app/tsp/v1/ returns 200 with the Dash page and local stylesheets, /app/tsp/v1 redirects there" t_smoke_check tsp index
add_test --slow "tsp:smoke: v1: Load of QAA2017-03 gives the trumpet with ALT 1.97 m, the slider another year" t_smoke_check tsp callback
add_test --slow "tsp:smoke: v1: raw-mode Load of QAA2017-03 gives time series traces and a resolution label" t_smoke_check tsp callback_raw
add_test --slow "tsp:smoke: 3 concurrent slow v1 Loads do not block GET /app/tsp/ (threaded workers)" t_smoke_check tsp concurrency
add_test --slow "tsp:smoke: GET /app/tsp/ returns 200 with the tab page (noindex, local stylesheets)" t_smoke_check tsp tabs_index
add_test --slow "tsp:smoke: GET /app/tsp/?n=qaa2017-03 returns 200 and its load callback selects and loads QAA2017-03" t_smoke_check tsp link
add_test --slow "tsp:smoke: start.sh --check-api (the deploy post-check) gets 200 from the stub API's metadata" t_smoke_check_api tsp
add_test --slow "tsp:smoke: app log has no traceback or error" t_smoke_log_tsp
add_test --slow "tsp:smoke: without MDB_API_BASE_URL the app stops with a one-line configuration error" t_smoke_noconf tsp

# Selection: one grep over all names (line numbers of the matching names)
SELECTED=() SKIPPED=0
MATCHED=" $(printf '%s\n' "${T_NAMES[@]}" | grep -nE -- "$TEST_FILTER" | cut -d: -f1 | tr '\n' ' ' || true) "
for i in "${!T_NAMES[@]}"; do
  if [[ "$MATCHED" != *" $((i + 1)) "* ]] || { [ "$QUICK" -eq 1 ] && [ "${T_SLOW[i]}" -eq 1 ]; }; then
    SKIPPED=$((SKIPPED + 1))
  else
    SELECTED+=("$i")
  fi
done
[ "${#SELECTED[@]}" -gt 0 ] || { echo "no test selected (TEST_FILTER='$TEST_FILTER', quick=$QUICK)" >&2; exit 2; }

# the image check containers run in the background while the unit tests run
for app in "${APPS[@]}"; do
  for i in "${SELECTED[@]}"; do
    if [ "${T_NEEDS[i]}" = "img_$app" ]; then img_start "$app"; break; fi
  done
done
for app in "${UNIT_SUITES[@]}"; do
  UNITS=()
  for i in "${SELECTED[@]}"; do
    [ "${T_CMDS[i]}" != "UNIT $app" ] || UNITS+=("${T_NAMES[i]#"$app:"}")
  done
  [ "${#UNITS[@]}" -eq 0 ] || run_unit "$app" "${UNITS[@]}"
done

for i in "${SELECTED[@]}"; do
  case "${T_CMDS[i]}" in "UNIT "*) continue ;; esac
  [ -z "${T_NEEDS[i]}" ] || run_setup "${T_NEEDS[i]}"
  read -ra cmd <<< "${T_CMDS[i]}"   # function and arguments; the arguments have no spaces
  run_test "${T_NAMES[i]}" "${cmd[@]}"
done

[ "$SKIPPED" -eq 0 ] || echo "SKIPPED: $SKIPPED test(s) (filter/quick)"
TOTAL=$((PASSED + FAILED))
if [ "$FAILED" -eq 0 ]; then
  echo "ALL $TOTAL TESTS PASSED"
  exit 0
fi
echo "$FAILED OF $TOTAL TESTS FAILED"
exit 1
