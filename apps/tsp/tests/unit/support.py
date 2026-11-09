"""Shared helpers of the unit tests (tests/unit/test_*.py).

The unit tests run inside the built image, as the app user tsp (uid 30001), in one
container with --network none (see run_unit.py and tests/run.sh). The app's modules are
imported from /app as top-level modules, as gunicorn does (TSP_APP_DIR overrides the
directory). tests/run.sh sets MDB_API_BASE_URL to an unreachable dummy in that container,
so importing app.py works. With APP_SRC set, tests/run.sh copies the checkout's app/ over
/app first, so the checkout's code is tested without a rebuild.

Import it first in every test module:  import support  # noqa: F401
"""
import os
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(os.environ.get("TSP_APP_DIR", "/app"))
for p in (str(TESTS_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)
