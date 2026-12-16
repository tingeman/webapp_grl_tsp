"""The station header and its map on tsp's tab page at /app/tsp/ (core/tabpage/cards/header.py,
PLAN_station-map T3, T4), against the fake API (tests/tsp/fake_api.py) in the browser emulation
of tests/core/tabpage_browser.py (support.TabPage): hidden before the first Load, then the
loaded station (not the dropdown's draft); the map's data only with DATAFORSYNINGEN_TOKEN; the
token in the page but never in the logs; no extra API request.

Fixture locations: made up (tests/tsp/fixtures/trim_metadata.py, LOCATIONS). Each test's
docstring is its name in the test output ("unit: station_header: <docstring>")."""
import dataclasses
import logging
import unittest

import support

from flask import Flask

from support import TabPage
from tabpage_browser import Browser, components

import config
import tabpage
import core.tabpage
from core.mdb import api_client as mdb_api
from core.tabpage.cards import header

P = "/app/tsp/"
QAA = "QAA2017-03"
QAA_LOGGER = "serial:QAA2017-03:A522C4"
M9 = "NUKI-SIS-M9"
KAN_OBO = "KAN-OBO-B"
TOKEN = "tsp-test-token-5f2c9a"
QAA_COORDS = "70.60120° N, 52.11870° W (WGS84), 41 m a.s.l."
M9_COORDS = "66.94020° N, 53.66550° W (WGS84), 18 m a.s.l."
# the catalogue's other stations with a location, by QAA (ILU16013T has none)
OTHERS_OF_QAA = ["GIOS-ITI", "GIOS-SIS", "KAN-OBO-B", "KAN2005-01", "NUKI-SIS-M9"]


def by_id(tree):
    return {c["props"]["id"]: c for c in components(tree) if isinstance(c["props"].get("id"), str)}


class Plain(Browser):
    """tsp's tab page with another PageConfig (dataclasses.replace of tsp's) on a server of its
    own, in the browser emulation."""

    LOAD_BUTTON = True

    def __init__(self, api, **changes):
        self.api = api
        self.prefix = P
        cfg = dataclasses.replace(tabpage.make_config(support.settings(support.api_url(api))), **changes)
        client = mdb_api.Client(**config.client_args(support.settings(support.api_url(api))))
        self.dash = core.tabpage.create_app(Flask("tsp_header_plain"), client, cfg)
        self.http = self.dash.server.test_client()
        self.reset_browser()


class ConfigTest(unittest.TestCase):
    def test_page_config(self):
        """tsp's PageConfig: the station header on, the map token from DATAFORSYNINGEN_TOKEN (default empty)"""
        base = {"MDB_API_BASE_URL": "http://x.invalid/mdb"}
        cfg = tabpage.make_config(config.load(base))
        self.assertTrue(cfg.station_header)
        self.assertEqual(cfg.map_token, "")
        cfg = tabpage.make_config(config.load(dict(base, DATAFORSYNINGEN_TOKEN=f" {TOKEN} ")))
        self.assertEqual(core.tabpage.pageconfig.map_token(cfg), TOKEN)

    def test_token_setting(self):
        """DATAFORSYNINGEN_TOKEN: stripped, empty means none; not in the settings' repr; an invalid one names the variable but not its value"""
        s = config.load({"MDB_API_BASE_URL": "http://x.invalid/mdb", "DATAFORSYNINGEN_TOKEN": TOKEN})
        self.assertEqual(s.dataforsyningen_token, TOKEN)
        self.assertNotIn(TOKEN, repr(s))
        self.assertEqual(config.load({"MDB_API_BASE_URL": "http://x.invalid/mdb"}).dataforsyningen_token, "")
        with self.assertRaises(config.ConfigError) as cm:
            config.load({"MDB_API_BASE_URL": "http://x.invalid/mdb", "DATAFORSYNINGEN_TOKEN": "abc def"})
        self.assertIn("DATAFORSYNINGEN_TOKEN", str(cm.exception))
        self.assertNotIn("abc def", str(cm.exception))


class HeaderTest(unittest.TestCase):
    def setUp(self):
        self.api = support.api()

    def test_layout_without_token(self):
        """without a token: the header in the page (hidden), no map column, no map stores, no map files linked"""
        page = TabPage(self.api)
        ids = by_id(page.http.get(P + "_dash-layout").get_json())
        self.assertTrue(ids["station-header"]["props"]["hidden"])
        self.assertNotIn("station-map-col", ids)
        self.assertNotIn("station-map-config", ids)
        body = page.http.get(P).get_data(as_text=True)
        self.assertNotIn("stationmap.js", body)
        self.assertNotIn("leaflet", body)

    def test_hidden_before_load(self):
        """before the first Load the header is hidden, also after picking a station (a draft)"""
        page = TabPage(self.api).visit("")
        self.assertIsNone(page.header())
        page.set("mast.value", QAA)
        self.assertIsNone(page.header())

    def test_follows_load(self):
        """Load: the header shows the loaded station (name, coordinates); picking another station changes nothing until Load; a station without elevation and an approximate position"""
        page = TabPage(self.api).visit("")
        page.set("mast.value", QAA)
        page.press()
        self.assertEqual(page.header(), {"name": QAA, "coords": QAA_COORDS, "map": None})
        page.set("mast.value", M9)
        self.assertEqual(page.header()["name"], QAA)        # a draft: still the loaded station
        page.press()
        self.assertEqual(page.header(), {"name": M9, "coords": M9_COORDS, "map": None})
        page.set("mast.value", KAN_OBO)
        page.press()
        self.assertEqual(page.header()["coords"], "67.01530° N, 50.68940° W (WGS84) (approximate position)")

    def test_no_location(self):
        """a station without a location: the name, no coordinates line, no map"""
        page = TabPage(self.api, DATAFORSYNINGEN_TOKEN=TOKEN).visit("?st=ILU16013T")
        self.assertEqual(page.header(), {"name": "ILU16013T", "coords": None, "map": None})

    def test_link(self):
        """a link loads at once: the header shows its station"""
        page = TabPage(self.api).visit("?st=" + QAA)
        self.assertEqual(page.header()["name"], QAA)

    def test_map_data(self):
        """with a token: the map's data follows the Load: the loaded station's installations (shared locations on one marker), the other stations with a location"""
        page = TabPage(self.api, DATAFORSYNINGEN_TOKEN=TOKEN).visit("")
        page.set("mast.value", QAA)
        page.press()
        data = page.header()["map"]
        self.assertEqual(data["station"], QAA)
        self.assertEqual(data["current"], [{"lat": 70.6012, "lon": -52.1187, "label": QAA, "installations": [QAA]}])
        self.assertTrue(all(m["station"] for m in data["others"]))
        self.assertEqual(sorted(m["label"] for m in data["others"]), OTHERS_OF_QAA)
        page.set("mast.value", M9)
        page.press()
        data = page.header()["map"]
        self.assertEqual(data["station"], M9)
        self.assertEqual({m["label"] for m in data["current"]}, {M9})
        self.assertEqual(sorted(i for m in data["current"] for i in m["installations"]),
                         ["NUKI-SIS-M9-MAST", "SIS2024-03", "SIS2026-02"])
        self.assertNotIn(M9, [m["label"] for m in data["others"]])
        self.assertIn(QAA, [m["label"] for m in data["others"]])

    def test_token_in_page(self):
        """with a token: it is in the page's map config store, the map files are linked and served under /app/tsp/base/"""
        page = TabPage(self.api, DATAFORSYNINGEN_TOKEN=TOKEN)
        ids = by_id(page.http.get(P + "_dash-layout").get_json())
        self.assertEqual(ids["station-map-config"]["props"]["data"]["token"], TOKEN)
        self.assertEqual(ids["station-map-col"]["props"]["md"], 4)
        body = page.http.get(P).get_data(as_text=True)
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS:
            self.assertIn(P + "base/" + name + "?m=", body)
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS + core.tabpage.MAP_IMAGES:
            self.assertEqual(page.http.get(P + "base/" + name).status_code, 200, name)
        # the previous page (/app/tsp/v1/) links nothing of the map
        v1 = page.http.get("/app/tsp/v1/").get_data(as_text=True)
        self.assertNotIn("stationmap.js", v1)

    def test_token_not_logged(self):
        """the token is never logged: making the server, a Load, the map's data"""
        records = []

        class Keep(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        root, handler = logging.getLogger(), Keep(level=logging.DEBUG)
        old = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            page = TabPage(self.api, DATAFORSYNINGEN_TOKEN=TOKEN).visit("")
            page.set("mast.value", QAA)
            page.press()
            page.http.get(P)
        finally:
            root.removeHandler(handler)
            root.setLevel(old)
        self.assertTrue(records)        # something was logged (the handler works)
        self.assertFalse([m for m in records if TOKEN in m])

    def test_no_extra_requests(self):
        """the header and its map cost no API request: the same requests as the page without a header (page load, pick, Load, another Load)"""
        def flow(page):
            page.visit("")
            page.set("mast.value", QAA)
            page.press()
            page.set("mast.value", M9)
            page.press()
            # "end" of the last chunk is the time of the request (now): left out
            return sorted((path, tuple(sorted((k, v) for k, v in p.items() if k != "end")))
                          for path, p in list(self.api.requests))

        with_header = flow(TabPage(self.api, DATAFORSYNINGEN_TOKEN=TOKEN))
        self.api.reset()
        without = flow(Plain(self.api, station_header=False))
        self.assertEqual(with_header, without)
        self.assertEqual(len(support.requests_to(self.api, "metadata")), 1)
        self.assertEqual([p["station"] for p in support.requests_to(self.api, "v2metadata")], [QAA, M9])


if __name__ == "__main__":
    unittest.main()
