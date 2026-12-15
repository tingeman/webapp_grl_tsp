"""Shared helpers of the unit tests (tests/nuki/unit/test_*.py).

The unit tests run inside the built image, as the app user webapp (uid 30000), in one
container with --network none (see run_unit.py and tests/run.sh). The app is imported from
/app/apps/nuki (NUKI_APP_DIR overrides it); tests/run.sh sets nuki's MDB_API_* variables
in the container environment (config.settings is loaded from it on first use; each test
replaces it with settings pointed at its stub API, see ApiTestCase). With APP_SRC set,
tests/run.sh copies the checkout's apps/ and core/ over /app first, so the checkout's code
is tested without a rebuild.

Every test gets its own stub API (tests/nuki/fake_api.py) on 127.0.0.1 in a thread, and the
backend settings of the app pointed at it (root URL form, .../mdb; self.v1_url is the
production form .../mdb/api/v1), with no retries and no backoff unless a test sets them. No
test depends on another.
"""
import dataclasses
import os
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(os.environ.get("NUKI_APP_DIR", "/app/apps/nuki"))
# the shared modules nuki's pages use (core/mdb/, PLAN_tsp-tabs T1): /app/core/mdb in the image
CORE_MDB_DIR = APP_DIR.parent.parent / "core" / "mdb"
for p in (str(TESTS_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)
# the browser emulation of the shared tab page (tests/core/tabpage_browser.py), shared with tsp
if str(TESTS_DIR.parent / "core") not in sys.path:
    sys.path.append(str(TESTS_DIR.parent / "core"))

import config  # noqa: E402
import fake_api  # noqa: E402

FIXTURES = TESTS_DIR / "fixtures"


class ApiTestCase(unittest.TestCase):
    """Base class: a fresh stub API per test, and the app's settings pointed at it."""

    def setUp(self):
        self.server = fake_api.make_server(FIXTURES, 0, "127.0.0.1")
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.root_url = f"http://127.0.0.1:{self.server.server_port}/mdb"
        self.v1_url = self.root_url + "/api/v1"
        self.base_url = self.root_url
        self.use_settings(config.load({
            "MDB_API_BASE_URL": self.base_url,
            "MDB_API_TIMEOUT_S": "5",
            "MDB_API_MAX_RETRIES": "0",
            "MDB_API_BACKOFF_S": "0",
            "MDB_API_MAX_PARALLEL": "2",
            "MDB_API_RAW_CHUNK_YEARS": "1",
        }))

    def use_settings(self, settings):
        """config.settings is ``settings`` until the end of the test."""
        patcher = mock.patch.object(config, "settings", settings)
        patcher.start()
        self.addCleanup(patcher.stop)

    def set_settings(self, **values):
        """config.settings with these fields changed (a copy: the settings are frozen), until
        the end of the test."""
        self.use_settings(dataclasses.replace(config.settings, **values))

    def api_requests(self, endpoint):
        """Query parameters of the requests to <endpoint>, a path suffix ("metadata": v1 and
        v2, "v2/metadata", "measurements/raw")."""
        return [params for path, params in self.server.requests if path.endswith("/" + endpoint)]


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


class ManualThreads:
    """A ``start_thread`` for api_client.Client that starts nothing: the background worker's
    target is kept until the test runs it with run() (in the test's thread, so the requests
    it makes are deterministic)."""

    def __init__(self):
        self.targets = []

    def __call__(self, target):
        self.targets.append(target)

    def run(self):
        """Run the kept targets (and any started meanwhile); returns how many ran."""
        n = 0
        while self.targets:
            self.targets.pop(0)()
            n += 1
        return n
