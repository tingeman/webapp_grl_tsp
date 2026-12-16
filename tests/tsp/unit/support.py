"""Shared helpers of the unit tests (tests/tsp/unit/test_*.py).

The unit tests run inside the built image, as the app user webapp (uid 30000), in one
container with --network none (see run_unit.py and tests/run.sh). The app's modules (app,
config, tabpage, the package v1) are imported from /app/apps/tsp, the import root, as gunicorn does (TSP_APP_DIR overrides
the directory). tests/run.sh sets MDB_API_BASE_URL to an unreachable dummy in that container,
so importing app.py works. With APP_SRC set, tests/run.sh copies the checkout's apps/ and
core/ over /app first, so the checkout's code is tested without a rebuild.

run_unit.py runs every test on its own (no setUpClass), so shared things are module-level
and created on first use:

    api()                      the fake monitoring_db API (tests/tsp/fake_api.py) in a thread on
                               127.0.0.1, one per process, reset (request log, forced errors)
    api_url(server)            its base URL in the production form (http://.../mdb)
    settings(base_url, **env)  app settings (config.load) pointed at a URL
    open_page(base_url, **env) a new server (app.create_server) and a dash_page.Page on its v1
                               page (/app/tsp/v1/), opened
    TabPage(server, **env)     a new server and its tab page (/app/tsp/) in the browser emulation
                               of tests/core/tabpage_browser.py
    requests_to(server, endpoint)  the query parameters of the requests to "daily"/"raw"/"metadata"
                               (v1)/"v2metadata"
    silent_port(), closed_port()   for timeout and connection-refused tests

Import it first in every test module:  import support  # noqa: F401
"""
import functools
import os
import socket
import sys
import threading
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(os.environ.get("TSP_APP_DIR", "/app/apps/tsp"))
for p in (str(TESTS_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)
# the browser emulation of the shared tab page (tests/core/tabpage_browser.py), shared with nuki
if str(TESTS_DIR.parent / "core") not in sys.path:
    sys.path.append(str(TESTS_DIR.parent / "core"))

import tabpage_browser  # noqa: E402

FIXTURES = TESTS_DIR / "fixtures"


@functools.lru_cache(maxsize=None)
def _server():
    import fake_api
    server = fake_api.make_server(FIXTURES, 0, "127.0.0.1")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def api():
    """The fake API, reset: empty request log, no forced answer, no delay."""
    server = _server()
    server.reset()
    return server


def api_url(server) -> str:
    return f"http://127.0.0.1:{server.server_port}/mdb"


def requests_to(server, endpoint: str) -> list:
    suffix = {"daily": "/api/v2/measurements/daily", "raw": "/api/v2/measurements/raw",
              "metadata": "/api/v1/metadata", "v2metadata": "/api/v2/metadata"}[endpoint]
    return [params for path, params in list(server.requests) if path.endswith(suffix)]


def settings(base_url: str, **env):
    import config
    values = {"MDB_API_BASE_URL": base_url, "MDB_API_TIMEOUT_S": "5"}
    values.update({k: str(v) for k, v in env.items()})
    return config.load(values)


def open_page(base_url: str, **env):
    """A fresh server for these settings (its own API clients and metadata caches) and the v1
    page on it, opened, through the Flask test client."""
    import app as app_module
    import dash_page
    server, _v1, _tabs = app_module.create_server(settings(base_url, **env))
    client = server.test_client()

    def get_json(path):
        r = client.get(path)
        if r.status_code != 200:
            raise AssertionError(f"GET {path}: HTTP {r.status_code}: {r.get_data(as_text=True)[:300]}")
        return r.get_json()

    def post_json(path, body):
        r = client.post(path, json=body)
        if r.status_code == 204:          # every output no_update
            return {}
        if r.status_code != 200:
            raise AssertionError(f"POST {path}: HTTP {r.status_code}: {r.get_data(as_text=True)[:300]}")
        return r.get_json()

    return dash_page.Page(get_json, post_json, app_module.V1_PREFIX).open()


class TabPage(tabpage_browser.Browser):
    """tsp's tab page at /app/tsp/ (apps/tsp/tabpage.py) in the browser emulation of
    tests/core/tabpage_browser.py: a new server (app.create_server) for these settings on the
    fake API ``server``, nothing loaded yet. ``self.server`` is the Flask server, ``self.api``
    the fake API."""

    LOAD_BUTTON = True

    def __init__(self, server, **env):
        import app as app_module
        self.api = server
        self.prefix = app_module.URL_PREFIX
        self.server, self.v1, self.dash = app_module.create_server(settings(api_url(server), **env))
        self.http = self.server.test_client()
        self.reset_browser()


def silent_port():
    """A listening TCP socket on 127.0.0.1 that never answers (connect succeeds, the read
    times out). Returns (socket, port); the caller closes the socket."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    return sock, sock.getsockname()[1]


def closed_port():
    """A port on 127.0.0.1 with nothing listening (connection refused)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port
