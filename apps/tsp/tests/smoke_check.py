"""HTTP checks of a running webapp_grl_tsp container, run inside it with the image's python
by tests/run.sh (docker exec <app> python /tests/smoke_check.py <check>), against the app on
127.0.0.1:8050. Prints "OK <details>" and exits 0, or prints the problem and exits 1.

  index      GET /app/tsp/ returns 200 and the Dash page with the /app/tsp/ prefix and the
             title "Thermal state of permafrost"
"""
import json
import re
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8050/app/tsp/"
TITLE = "Thermal state of permafrost"


def fail(msg):
    print(msg)
    sys.exit(1)


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        fail(f"GET {url}: HTTP {e.code}")
    except OSError as e:
        fail(f"GET {url}: {e}")


def check_index():
    status, body = get(BASE)
    if status != 200:
        fail(f"GET {BASE}: HTTP {status}")
    m = re.search(r'<script id="_dash-config" type="application/json">(.*?)</script>', body, re.S)
    if not m:
        fail(f"GET {BASE}: no _dash-config in the page: {body[:300]}")
    prefix = json.loads(m.group(1)).get("requests_pathname_prefix")
    if prefix != "/app/tsp/":
        fail(f"GET {BASE}: requests_pathname_prefix is {prefix!r}, expected '/app/tsp/'")
    if f"<title>{TITLE}</title>" not in body:
        fail(f"GET {BASE}: no <title>{TITLE}</title> in the page")
    print(f"OK 200, {len(body)} bytes, prefix {prefix}")


if __name__ == "__main__":
    {"index": check_index}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: fail(__doc__))()
