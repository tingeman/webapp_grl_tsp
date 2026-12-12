"""HTTP checks of a running webapp_grl_tsp container, run inside it with the image's python
by tests/run.sh (docker exec <app> python /tests/tsp/smoke_check.py <check>), against the app on
127.0.0.1:8050. Prints "OK <details>" and exits 0, or prints the problem and exits 1.

  index      GET /app/tsp/ returns 200 and the Dash page with the /app/tsp/ prefix and the
             title "Thermal state of permafrost"; the stylesheets come from /app/tsp/assets/
  callback   the page's callbacks over POST /app/tsp/_dash-update-component, as a browser
             (tests/tsp/dash_page.py): the borehole list comes from the API (the fake API of
             tests/tsp/fake_api.py); choosing QAA2017-03 and Load gives the trumpet of 2021-2022
             with "ALT: 1.97 m"; the year slider set to 2022 gives the trumpet of 2022-2023
  callback_raw  the same borehole with the Daily switch off and Load: the time series comes
             from /raw (the page's ts-graph has traces) and the label under it says
             "All measurements" or "Thinned: ..."
  concurrency  the fake API is made slow (GET /__delay); 3 Loads run at the same time and
             while they are in flight GET /app/tsp/ must answer within 2 s (the gunicorn
             workers are threaded); all Loads must succeed
"""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dash_page  # noqa: E402

ROOT = "http://127.0.0.1:8050"
PREFIX = "/app/tsp/"
TITLE = "Thermal state of permafrost"


def fail(msg):
    print(msg)
    sys.exit(1)


def _open(req):
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        fail(f"{req if isinstance(req, str) else req.full_url}: HTTP {e.code}: {e.read()[:300]!r}")
    except OSError as e:
        fail(f"{req if isinstance(req, str) else req.full_url}: {e}")


def get(path):
    return _open(ROOT + path)


def get_json(path):
    return json.loads(get(path)[1])


def post_json(path, body):
    req = urllib.request.Request(ROOT + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    status, text = _open(req)
    return {} if status == 204 else json.loads(text)


def check_index():
    status, body = get(PREFIX)
    if status != 200:
        fail(f"GET {PREFIX}: HTTP {status}")
    m = re.search(r'<script id="_dash-config" type="application/json">(.*?)</script>', body, re.S)
    if not m:
        fail(f"GET {PREFIX}: no _dash-config in the page: {body[:300]}")
    prefix = json.loads(m.group(1)).get("requests_pathname_prefix")
    if prefix != PREFIX:
        fail(f"GET {PREFIX}: requests_pathname_prefix is {prefix!r}, expected {PREFIX!r}")
    if f"<title>{TITLE}</title>" not in body:
        fail(f"GET {PREFIX}: no <title>{TITLE}</title> in the page")
    sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', body)
    if not any(s.startswith(PREFIX + "assets/bootstrap.min.css") for s in sheets):
        fail(f"GET {PREFIX}: Bootstrap is not served from {PREFIX}assets/: {sheets}")
    if any("://" in s for s in sheets) or re.search(r'<script[^>]+src="https?://', body):
        fail(f"GET {PREFIX}: the page loads a file from another server")
    status, css = get(PREFIX + "assets/bootstrap.min.css")
    if status != 200 or "Bootstrap" not in css[:300]:
        fail(f"GET {PREFIX}assets/bootstrap.min.css: HTTP {status}")
    print(f"OK 200, {len(body)} bytes, prefix {prefix}, {len(sheets)} local stylesheets")


def check_callback():
    page = dash_page.Page(get_json, post_json, PREFIX).open()
    options = [o["value"] for o in page.value("station.options") or []]
    if "QAA2017-03" not in options:
        fail(f"borehole list without QAA2017-03: {options} {page.text('stations-message.children')}")
    page.set("station.value", "QAA2017-03")
    if page.value("device.value") != "serial:A522C4":
        fail(f"logger not preselected: {page.value('device.value')}")
    page.click("load")
    title = dash_page.legend_title(page.value("trumpet-graph.figure"))
    for line in ("Hole: QAA2017-03", "Period: 2021-2022", "ALT: 1.97 m"):
        if line not in title:
            fail(f"trumpet legend without {line!r}: {title!r} (message: {page.text('message.children')})")
    page.set("year.value", 2022)
    title2 = dash_page.legend_title(page.value("trumpet-graph.figure"))
    if "Period: 2022-2023" not in title2:
        fail(f"slider to 2022: legend {title2!r}")
    print(f"OK load and slider: {title.replace('<br>', ' | ')} -> {title2.split('<br>')[1]}")


def check_callback_raw():
    page = dash_page.Page(get_json, post_json, PREFIX).open()
    page.set("station.value", "QAA2017-03")
    page.set("ts-daily.value", False)
    page.click("load")
    traces = (page.value("ts-graph.figure") or {}).get("data") or []
    resolution = page.text("ts-resolution.children")
    if not traces:
        fail(f"raw load without time series traces (message: {page.text('message.children')})")
    if not (resolution.startswith("All measurements") or resolution.startswith("Thinned:")):
        fail(f"raw load: resolution text {resolution!r} (message: {page.text('message.children')})")
    print(f"OK raw load: {len(traces)} traces, {resolution}")


def check_concurrency(loads=3, delay=6.0, limit=2.0):
    pages = []
    for _ in range(loads):
        page = dash_page.Page(get_json, post_json, PREFIX).open()
        page.set("station.value", "QAA2017-03")
        pages.append(page)
    results = [None] * loads

    def load(i):
        t0 = time.perf_counter()
        try:
            pages[i].click("load")
            results[i] = (time.perf_counter() - t0, pages[i].value("trumpet-graph.figure"),
                          pages[i].text("message.children"))
        except SystemExit:      # fail() inside a thread: the HTTP error is the result
            results[i] = (time.perf_counter() - t0, None, "request failed")
        except Exception as e:
            results[i] = (time.perf_counter() - t0, None, repr(e))

    # the API answers slowly from now on, so every Load stays in flight for seconds
    _open(f"http://mdb-api:8099/__delay?s={delay}")
    try:
        threads = [threading.Thread(target=load, args=(i,)) for i in range(loads)]
        for t in threads:
            t.start()
        time.sleep(1.0)         # all Loads are being served
        t0 = time.perf_counter()
        status, _ = get(PREFIX)
        index_s = time.perf_counter() - t0
        for t in threads:
            t.join(120)
    finally:
        _open("http://mdb-api:8099/__delay?s=0")
    alive = sum(t.is_alive() for t in threads)
    if alive or any(r is None for r in results):
        fail(f"{alive} Loads did not finish")
    bad = [r[2] for r in results if not r[1]]
    if bad:
        fail(f"{len(bad)} of {loads} Loads failed: {bad[0]}")
    if status != 200 or index_s > limit:
        fail(f"GET {PREFIX} during {loads} slow Loads: HTTP {status} after {index_s:.1f} s "
             f"(limit {limit:g} s); Loads took {max(r[0] for r in results):.1f} s")
    print(f"OK {loads} concurrent Loads (up to {max(r[0] for r in results):.1f} s each), "
          f"GET {PREFIX} answered in {index_s:.2f} s meanwhile")


if __name__ == "__main__":
    {"index": check_index, "callback": check_callback, "callback_raw": check_callback_raw,
     "concurrency": check_concurrency}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", lambda: fail(__doc__))()
