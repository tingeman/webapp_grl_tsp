"""Shared helpers of the unit tests of the shared package core (tests/core/unit/test_*.py).

The unit tests run inside the built image, as the app user webapp (uid 30000), in one
container with --network none and no app settings (see run_unit.py and tests/run.sh). core
is imported as a package from /app (on PYTHONPATH in the image; CORE_PARENT_DIR overrides
the directory): ``from core import trumpet``, ``from core.mdb import join``. With APP_SRC
set, tests/run.sh copies the checkout's apps/ and core/ over /app first, so the checkout's
code is tested without a rebuild.

FIXTURES is tests/tsp/fixtures: the recorded /api/v2/measurements/daily payloads that tsp's
fake API serves are also the golden input of core/trumpet.py (see that directory's README).

Import it first in every test module:  import support  # noqa: F401
"""
import os
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent.parent
CORE_PARENT_DIR = Path(os.environ.get("CORE_PARENT_DIR", "/app"))
if str(CORE_PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_PARENT_DIR))
# the browser emulation of the shared tab page (tests/core/tabpage_browser.py)
if str(TESTS_DIR / "core") not in sys.path:
    sys.path.append(str(TESTS_DIR / "core"))

FIXTURES = TESTS_DIR / "tsp" / "fixtures"
