"""tsp's tab page at /app/tsp/ (apps/tsp/tabpage.py, PLAN_tsp-tabs T5/T6) and the routing of the
tsp server (apps/tsp/app.py: the tab page at /app/tsp/, the previous version at /app/tsp/v1/),
against the fake API (tests/tsp/fake_api.py), counting its requests. The page's flows run in
the browser emulation of tests/core/tabpage_browser.py (support.TabPage: the server callbacks in
dependency order, the tab's gate and loader).

Fixture (tests/tsp/fixtures/README.md): the metadata of 7 stations trimmed from production
(QAA2017-03, GIOS-ITI, KAN-OBO-B, ILU16013T, KAN2005-01, NUKI-SIS-M9, GIOS-SIS), every one a
borehole by tsp's rules; daily data of QAA2017-03 (2021-08-01..2022-08-01, logger A522C4),
GIOS-ITI (2023) and KAN-OBO-B (1968). Each test's docstring is its name in the test output
("unit: tabpage: <docstring>")."""
import datetime as dt
import json
import re
import unittest

import support

from support import TabPage
from tabpage_browser import components, text_of

import app as app_module
import config
import tabpage
import texts                      # the tab page's texts (apps/tsp/texts.py)
from v1 import texts as v1_texts   # the previous page's (routing tests)
from core.mdb import api_client as mdb_api
from core.mdb import download as mdb_download
from core.tabpage import query, tabs
from core.tabpage import texts as tab_texts

P = "/app/tsp/"
V1 = "/app/tsp/v1/"
QAA = "QAA2017-03"
QAA_LOGGER = "serial:QAA2017-03:A522C4"
M9 = "NUKI-SIS-M9"
# made-up locations of the fixtures (tests/tsp/fixtures/trim_metadata.py, LOCATIONS)
QAA_LOC = {"lat": 70.6012, "lon": -52.1187, "elevation": 41.0, "position_quality": "GNSS Code"}
M9_LOC = {"lat": 66.9402, "lon": -53.6655, "elevation": 18.0, "position_quality": "GNSS Fixed"}
SIS2024_03_LOC = {"lat": 66.94071, "lon": -53.66412, "elevation": 17.2, "position_quality": "GNSS Differential"}
SIS2026_02_LOC = {"lat": 66.94055, "lon": -53.66498, "elevation": 17.6, "position_quality": "GNSS Fixed"}
BOREHOLES = ["GIOS-ITI", "GIOS-SIS", "ILU16013T", "KAN-OBO-B", "KAN2005-01", "NUKI-SIS-M9", "QAA2017-03"]


def period():
    """The page's default period: the last 10 hydrological years up to today (UTC)."""
    start, end = tabpage.default_period(10)
    return start.isoformat(), end.isoformat()


def load_query(station, logger, res="daily"):
    start, end = period()
    return f"?st={station}&logger={logger}&from={start}&to={end}&res={res}"


def chunk_starts(start):
    """The starts of the /daily chunks of 3 hydrological years from ``start`` (1 August) to today."""
    first = dt.date.fromisoformat(start)
    today = dt.datetime.now(dt.timezone.utc).date()
    out, year = [], first.year
    while dt.date(year, 8, 1) <= today:
        out.append(f"{year}-08-01T00:00:00Z")
        year += 3
    return out


def dash_config(body):
    m = re.search(r'<script id="_dash-config" type="application/json">(.*?)</script>', body, re.S)
    return json.loads(m.group(1)) if m else {}


def by_id(tree):
    return {c["props"]["id"]: c for c in components(tree) if isinstance(c["props"].get("id"), str)}


# ---- routing: the two pages on one server --------------------------------------------------

class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.api = support.api()
        self.server, _v1, _tabs = app_module.create_server(support.settings(support.api_url(self.api)))
        self.http = self.server.test_client()

    def get(self, path):
        r = self.http.get(path)
        return r.status_code, r.get_data(as_text=True), r.headers.get("Location")

    def test_pages(self):
        """GET /app/tsp/ is the tab page and /app/tsp/v1/ the previous version (200 each, their own prefix and title), without any API request"""
        status, body, _ = self.get(P)
        self.assertEqual(status, 200)
        self.assertEqual(dash_config(body)["requests_pathname_prefix"], P)
        self.assertIn(f"<title>{texts.TABS_PAGE_TITLE}</title>", body)
        self.assertIn('name="robots" content="noindex, nofollow"', body)
        status, body, _ = self.get(V1)
        self.assertEqual(status, 200)
        self.assertEqual(dash_config(body)["requests_pathname_prefix"], V1)
        self.assertIn(f"<title>{v1_texts.V1_PAGE_TITLE}</title>", body)
        for path in (P + "_dash-layout", V1 + "_dash-layout", P + "_dash-dependencies", V1 + "_dash-dependencies"):
            self.assertEqual(self.get(path)[0], 200, path)
        self.assertEqual(self.api.requests, [])

    def test_redirects(self):
        """/app/tsp/v1 (no slash) answers 301 to /app/tsp/v1/, /app/tsp to /app/tsp/"""
        status, _body, location = self.get("/app/tsp/v1")
        self.assertEqual((status, location), (301, V1))
        status, _body, location = self.get("/app/tsp")
        self.assertEqual((status, location), (301, P))

    def test_v1_routes_win(self):
        """/app/tsp/v1/... is the v1 page's (its layout, callbacks and assets), not the tab page's catch-all; /app/tsp/_dash-layout is the tab page's"""
        v1 = by_id(self.http.get(V1 + "_dash-layout").get_json())
        self.assertIn("station", v1)
        self.assertIn("device", v1)
        self.assertNotIn("mast", v1)
        tab = by_id(self.http.get(P + "_dash-layout").get_json())
        self.assertIn("mast", tab)
        self.assertIn("tabs", tab)
        self.assertNotIn("device", tab)
        outputs = {d["output"] for d in self.http.get(V1 + "_dash-dependencies").get_json()}
        self.assertTrue(any("trumpet-graph" in o for o in outputs))
        self.assertFalse(any("tab-content" in o for o in outputs))
        status, css, _ = self.get(V1 + "assets/style.css")
        self.assertEqual(status, 200)
        self.assertIn(".tsp-", css)
        self.assertEqual(self.get(P + "assets/v3.css")[0], 200)
        self.assertEqual(self.get(P + "base/style.css")[0], 200)
        # a path under v1 that is no v1 route: v1's own catch-all (its page), not the tab page
        status, body, _ = self.get(V1 + "something")
        self.assertEqual((status, dash_config(body).get("requests_pathname_prefix")), (200, V1))

    def test_links_between_pages(self):
        """the tab page's footer links to the previous version, and v1 links to the tab page"""
        tab = by_id(self.http.get(P + "_dash-layout").get_json())
        link = tab["footer-link-0"]
        self.assertEqual((text_of(link), link["props"]["href"]), (texts.TABS_V1_LINK, V1))
        v1 = by_id(self.http.get(V1 + "_dash-layout").get_json())
        link = v1["new-page-link"]
        self.assertEqual((text_of(link), link["props"]["href"]), (v1_texts.V1_NEW_LINK, P))


# ---- the page's configuration and layout ---------------------------------------------------

class ConfigTest(unittest.TestCase):
    def test_layout(self):
        """the tab page: tsp's title and footer, no badge or banner, a searchable Station dropdown with nothing chosen, a Load button, the tab area asking for a station and Load"""
        api = support.api()
        server, _v1, _tabs = app_module.create_server(support.settings(support.api_url(api)))
        tree = server.test_client().get(P + "_dash-layout").get_json()
        ids = by_id(tree)
        self.assertIn(texts.TITLE, [text_of(c) for c in components(tree) if c["type"] == "H1"])
        self.assertNotIn("banner", ids)
        self.assertFalse([c for c in components(tree) if c["type"] == "Badge"])
        mast = ids["mast"]
        self.assertIsNone(mast["props"].get("value"))
        self.assertEqual(mast["props"]["placeholder"], texts.TABS_STATION_PLACEHOLDER)
        self.assertNotEqual(mast["props"].get("searchable"), False)      # dcc.Dropdown's default: True
        labels = [text_of(c) for c in components(tree) if c["type"] == "Label"]
        self.assertIn(texts.TABS_STATION, labels)
        self.assertEqual(ids["load"]["type"], "Button")
        self.assertEqual(text_of(ids["tab-content"]), texts.TABS_EMPTY)
        footer = next(c for c in components(tree) if c["type"] == "Footer")
        self.assertIn(texts.FOOTER, text_of(footer))

    def test_page_config(self):
        """tsp's PageConfig: Load button, nothing preselected, noindex, the default period of TSP_DEFAULT_YEARS hydrological years, the download as tsp_<station>_<years>.xlsx"""
        cfg = tabpage.make_config(config.load({"MDB_API_BASE_URL": "http://x.invalid/mdb", "TSP_DEFAULT_YEARS": "3"}))
        self.assertEqual(cfg.url_prefix, P)
        self.assertTrue(cfg.load_button)
        self.assertFalse(cfg.preselect_station)
        self.assertTrue(cfg.noindex)
        self.assertIsNone(cfg.badge)
        self.assertIsNone(cfg.banner)
        start, end = cfg.default_period()
        today = dt.datetime.now(dt.timezone.utc).date()
        self.assertEqual(end, today)
        self.assertEqual(start, dt.date((today.year if today.month >= 8 else today.year - 1) - 2, 8, 1))
        self.assertEqual(tabpage.default_period(10, dt.date(2026, 12, 15)), (dt.date(2017, 8, 1), dt.date(2026, 12, 15)))
        self.assertEqual(tabpage.default_period(10, dt.date(2026, 7, 31)), (dt.date(2016, 8, 1), dt.date(2026, 7, 31)))
        w = cfg.download_wording
        self.assertEqual(mdb_download.filename(QAA, 2021, 2022, w.prefix), "tsp_QAA2017-03_2021-2022.xlsx")
        self.assertEqual((w.title, w.station), (texts.TABS_XLSX_TITLE, texts.TABS_XLSX_STATION))

    def test_client_settings(self):
        """the tab page's client takes the MDB_API_* settings (MDB_API_MAX_RETRIES default 2) and uses tsp's metadata cache for the station list and the links"""
        s = config.load({"MDB_API_BASE_URL": "http://x.invalid/mdb/", "MDB_API_TIMEOUT_S": "7",
                         "MDB_API_MAX_PARALLEL": "3", "MDB_API_DAILY_CHUNK_YEARS": "2", "MDB_API_RAW_CHUNK_YEARS": "1"})
        c = mdb_api.Client(**config.client_args(s))
        self.assertEqual((c.base_url, c.timeout_s, c.max_retries, c.max_parallel, c.daily_chunk_years,
                          c.raw_chunk_years), ("http://x.invalid/mdb", 7.0, 2, 3, 2, 1))
        api = support.api()
        c = mdb_api.Client(**config.client_args(support.settings(support.api_url(api))))
        entries = tabpage.catalogue(c)
        self.assertEqual([e["name"] for e in entries], BOREHOLES)
        self.assertEqual(entries[-1], {"name": QAA, "label": QAA, "station_identifiers": [QAA], "location": QAA_LOC})
        self.assertIs(c.metadata_v1(), c.metadata_v1())
        self.assertEqual(len(support.requests_to(api, "metadata")), 1)
        entry = tabpage.entry(c, M9)
        self.assertEqual(entry["name"], M9)
        self.assertEqual([lg["value"] for lg in entry["loggers"]],
                         ["deveui:feedbeefcafe0001", "serial:NUKI-SIS-M9:12215"])     # by first measurement
        self.assertEqual([p["station"] for p in support.requests_to(api, "v2metadata")], [M9])

    def test_locations(self):
        """the catalogue carries each station's location (None for ILU16013T), the entry and the model M9's and its installations' (own or the station's); no extra request"""
        api = support.api()
        c = mdb_api.Client(**config.client_args(support.settings(support.api_url(api))))
        locs = {e["name"]: e["location"] for e in tabpage.catalogue(c)}
        self.assertEqual(locs[QAA], QAA_LOC)
        self.assertEqual(locs[M9], M9_LOC)
        self.assertIsNone(locs["ILU16013T"])
        self.assertEqual(sum(loc is not None for loc in locs.values()), len(BOREHOLES) - 1)
        self.assertEqual(tabpage.entry(c, M9)["location"], M9_LOC)
        model = c.station_model(M9)
        self.assertEqual(model["location"], M9_LOC)
        self.assertEqual({i["identifier"]: i["location"] for i in model["installations"]},
                         {"SIS2024-03": SIS2024_03_LOC, "SIS2026-02": SIS2026_02_LOC, "NUKI-SIS-M9-MAST": M9_LOC})
        self.assertEqual(c.station_model("GIOS-ITI")["installations"][0]["location"],
                         locs["GIOS-ITI"])     # GIOS2023-07: the station's
        self.assertEqual(len(support.requests_to(api, "metadata")), 1)
        self.assertEqual([p["station"] for p in support.requests_to(api, "v2metadata")], [M9, "GIOS-ITI"])


# ---- the page in a browser -----------------------------------------------------------------

class PageTest(unittest.TestCase):
    def setUp(self):
        self.api = support.api()

    def page(self, **env):
        return TabPage(self.api, **env)

    def test_station_list(self):
        """page load: the station list is tsp's boreholes (with NUKI-SIS-M9), sorted, nothing selected, no tabs; one v1 metadata request and no other"""
        page = self.page().visit("")
        self.assertEqual([o["value"] for o in page.props["mast.options"]], BOREHOLES)
        self.assertEqual([o["label"] for o in page.props["mast.options"]], BOREHOLES)    # names = identifiers
        self.assertIsNone(page.props["mast.value"])
        self.assertIsNone(page.props["loaded.data"])
        self.assertEqual(page.tab_labels(), [])
        self.assertEqual([path for path, _ in self.api.requests], ["/mdb/api/v1/metadata"])

    def test_pick_station(self):
        """picking a station fills its loggers (All loggers with two) and the default period, but loads nothing: no tabs, no measurement request, one v2 metadata request"""
        page = self.page().visit("")
        page.set("mast.value", QAA)
        self.assertEqual(page.props["logger.value"], QAA_LOGGER)
        self.assertEqual((page.props["period.start_date"], page.props["period.end_date"]), period())
        self.assertLessEqual(page.props["period.min_date_allowed"], period()[0])
        page.set("mast.value", M9)
        self.assertEqual(page.props["logger.value"], "all:" + M9)
        self.assertEqual((page.props["period.start_date"], page.props["period.end_date"]), period())
        self.assertEqual(page.tab_labels(), [])
        self.assertIsNone(page.props.get("model.data"))
        self.assertEqual(page.measurement_requests(), [])
        self.assertEqual(page.fetches, [])
        self.assertEqual([p["station"] for p in support.requests_to(self.api, "v2metadata")], [QAA, M9])

    def test_load(self):
        """Load: the query (st, logger, from, to, res), the tabs (the borehole, Recording devices), the open tab loads its installation's /daily in chunks of 3 hydrological years; the address bar gets in="""
        page = self.page().visit("")
        page.set("mast.value", QAA)
        q = page.press()
        self.assertEqual(q, load_query(QAA, QAA_LOGGER))
        self.assertEqual(page.tab_labels(), [QAA, tabs.DEVICES])
        self.assertEqual(page.props["tabs.value"], QAA)
        self.assertEqual(page.fetches, [QAA])
        daily = page.measurement_requests("daily")
        self.assertEqual(page.measurement_requests("raw"), [])
        self.assertEqual(sorted(p["start"] for p in daily), chunk_starts(period()[0]))
        for p in daily:
            self.assertEqual((p["installation"], p["station"], p["serial"]), (QAA, QAA, "A522C4"))
            self.assertNotIn("sensor_name__in", p)
        self.assertEqual(page.props["url-query.data"], q + "&in=" + QAA)
        self.assertIsNone(page.props.get("load-note.children"))
        # the data reached the tab: the time series of the 20 ground temperature depths
        store = page.stores[QAA]
        self.assertNotIn("error", store)
        traces = store["parts"]["gt_timeseries"]["figure"]["data"]
        self.assertEqual(len([t for t in traces if t.get("name", "").endswith(" m")]), 20)

    def test_parallel_cap(self):
        """Load: at most MDB_API_MAX_PARALLEL requests in flight (4 chunks of /daily, 2 at a time with MDB_API_MAX_PARALLEL=2)"""
        page = self.page(MDB_API_MAX_PARALLEL=2).visit("")
        page.set("mast.value", QAA)
        self.api.delay = 0.2
        try:
            page.press()
        finally:
            self.api.delay = 0
        self.assertEqual(len(page.measurement_requests("daily")), len(chunk_starts(period()[0])))
        self.assertEqual(self.api.max_inflight, 2)

    def test_second_tab(self):
        """a station with a mast and two boreholes: its tabs in order; after Load another tab loads on its first visit (no press) and writes in=; back to the first tab: no request"""
        page = self.page().visit("")
        page.set("mast.value", M9)
        q = page.press()
        self.assertEqual(q, load_query(M9, "all:" + M9))
        self.assertEqual(page.tab_labels(), ["SIS2024-03", "SIS2026-02", "NUKI-SIS-M9-MAST", tabs.DEVICES])
        self.assertEqual(page.fetches, ["SIS2024-03"])
        self.assertEqual({p["installation"] for p in page.measurement_requests()}, {"SIS2024-03"})
        page.set("tabs.value", "SIS2026-02")
        self.assertEqual(page.fetches, ["SIS2024-03", "SIS2026-02"])
        self.assertEqual(page.props["url-query.data"], q + "&in=SIS2026-02")
        self.assertEqual(page.props["url.search"], q)       # a tab adds no history entry
        n = len(page.measurement_requests())
        page.set("tabs.value", "SIS2024-03")
        self.assertEqual(len(page.measurement_requests()), n)
        self.assertEqual(page.calls.count("press_load"), 1)

    def test_recording_devices(self):
        """the Recording devices tab: filtered /daily requests (the station, the logger, sensor_name__in of its sensors outside the installations) and data; no installation= and in= removed from the address bar"""
        page = self.page().visit("")
        page.set("mast.value", QAA)
        q = page.press()
        n = len(page.measurement_requests())
        page.set("tabs.value", tabs.DEVICES)
        self.assertEqual(page.fetches, [QAA, tabs.DEVICES])
        made = page.measurement_requests()[n:]
        self.assertTrue(made)
        for p in made:
            self.assertEqual((p["station"], p["serial"]), (QAA, "A522C4"))
            self.assertNotIn("installation", p)
            self.assertTrue(p["sensor_name__in"])
            self.assertNotIn("GroundTemp", p["sensor_name__in"])
        self.assertTrue(page.stores[tabs.DEVICES]["parts"])
        self.assertEqual(page.props["url-query.data"], q)

    def test_settings_changed(self):
        """a control changed after a Load: the settings note, nothing fetched; Load again with the same settings: nothing"""
        page = self.page().visit("")
        page.set("mast.value", QAA)
        page.press()
        n = len(self.api.requests)
        page.set("resolution.value", "full")
        self.assertEqual(page.props["load-note.children"], tab_texts.SETTINGS_CHANGED)
        self.assertEqual(page.measurement_requests()[n:], [])
        page.set("resolution.value", "daily")
        self.assertIsNone(page.press())
        self.assertEqual(page.fetches, [QAA])

    def test_qr_link(self):
        """?n=qaa2017-03 (a printed QR code, lower case): loads once without a press; the address bar shows ?st=QAA2017-03...&in=QAA2017-03; the v1 metadata is fetched once"""
        page = self.page().visit("?n=qaa2017-03")
        start, end = period()
        self.assertEqual(page.controls(), (QAA, QAA_LOGGER, start, end, "daily"))
        self.assertEqual(page.props["tabs.value"], QAA)
        self.assertEqual(page.fetches, [QAA])
        self.assertEqual(page.props["url-query.data"], load_query(QAA, QAA_LOGGER) + "&in=" + QAA)
        self.assertNotIn("press_load", page.calls)
        self.assertIsNone(page.link_note())
        self.assertEqual(len(support.requests_to(self.api, "metadata")), 1)

    def test_link_installation(self):
        """?n=sis2021-01 (an installation and an old identifier of its station): station GIOS-SIS with the tab SIS2021-01, loaded once"""
        page = self.page().visit("?n=sis2021-01")
        self.assertEqual(page.props["mast.value"], "GIOS-SIS")
        self.assertEqual(page.props["tabs.value"], "SIS2021-01")
        self.assertEqual(page.fetches, ["SIS2021-01"])
        self.assertEqual({p["installation"] for p in page.measurement_requests()}, {"SIS2021-01"})
        self.assertEqual(page.props["url-query.data"],
                         load_query("GIOS-SIS", "serial:GIOS-SIS:A53BA5") + "&in=SIS2021-01")
        self.assertIsNone(page.link_note())

    def test_link_old_station_identifier(self):
        """?st=gios2023-07 (the old identifier of GIOS-ITI, also its borehole): GIOS-ITI loaded, the clean form written"""
        page = self.page().visit("?st=gios2023-07")
        self.assertEqual(page.props["mast.value"], "GIOS-ITI")
        self.assertEqual(page.props["tabs.value"], "GIOS2023-07")
        self.assertEqual(page.props["url-query.data"],
                         load_query("GIOS-ITI", "serial:GIOS-ITI:A5444C") + "&in=GIOS2023-07")

    def test_link_not_found(self):
        """a link to nothing in monitoring_db (?n=sis2019-02, printed but not in the database): the not-found note, nothing selected, no measurement request"""
        page = self.page().visit("?n=sis2019-02")
        self.assertEqual(page.link_note(), tab_texts.LINK_NOT_FOUND.format(name="sis2019-02"))
        self.assertIsNone(page.props["mast.value"])
        self.assertIsNone(page.props["loaded.data"])
        self.assertEqual(page.tab_labels(), [])
        self.assertEqual(page.measurement_requests(), [])
        self.assertIsNone(page.props.get("url-query.data"))

    def test_api_down(self):
        """the station list cannot be loaded: tsp's alert with the reason, no station list"""
        self.api.force, self.api.force_only = (503, {"error": {"code": "X", "message": "down", "details": {}}}), "metadata"
        page = self.page().visit("")
        message = text_of(page.props["masts-message.children"])
        self.assertIn(texts.TABS_STATIONS_UNAVAILABLE.split("{")[0].strip(), message)
        self.assertIn("down", message)
        self.assertEqual(page.props["mast.options"], [])


class QueryTest(unittest.TestCase):
    def test_query_form(self):
        """the query a Load writes for tsp keeps the logger value readable (serial:<station>:<serial>)"""
        q = query.build({"st": QAA, "logger": QAA_LOGGER, "from": "2017-08-01", "to": "2026-12-15", "res": "daily"})
        self.assertEqual(q, "?st=QAA2017-03&logger=serial:QAA2017-03:A522C4&from=2017-08-01&to=2026-12-15&res=daily")


if __name__ == "__main__":
    unittest.main()
