"""The station header and its map on nuki's v3 page at /app/nuki/v3/ (core/tabpage/cards/header.py,
PLAN_station-map T3, T4), on the stub monitoring_db API (tests/nuki/fake_api.py) in the browser
emulation of tests/core/tabpage_browser.py: the page has no Load button, so the header follows
the picked mast; the map's data only with DATAFORSYNINGEN_TOKEN; the token in the page but
never in the logs; no extra API request; nuki's v2 page links nothing of the map.

Fixture locations: made up (tests/nuki/fixtures/make_fixtures.py, LOCATIONS). Each test's
docstring is its name in the test output ("unit: v3_header: <docstring>")."""
import dataclasses
import json
import logging

from flask import Flask

from support import ManualThreads

from test_v3_borehole import BoreholeCase  # noqa: E402
from test_v3_page import M9  # noqa: E402
from tabpage_browser import components  # noqa: E402

import config  # noqa: E402
import core.tabpage  # noqa: E402
import tabpage  # noqa: E402  (apps/nuki/tabpage.py: nuki's PageConfig, the page at /app/nuki/v3/)
from core.mdb.api_client import Client  # noqa: E402
from core.tabpage.cards import header  # noqa: E402

P = tabpage.URL_PREFIX
M6 = "NUKI-SIS-M6"
M12 = "NUKI-SIS-M12"
M13 = "NUKI-SIS-M13"
TOKEN = "nuki-test-token-7d41e0"
M9_COORDS = "66.94050° N, 53.66010° W (WGS84), 18 m a.s.l."


class Page(BoreholeCase):
    """nuki's v3 page (live: no Load button), with DATAFORSYNINGEN_TOKEN = ``TOKEN`` (None: unset)."""

    LOAD_BUTTON = False
    TOKEN = None

    def setUp(self):
        super().setUp()
        if self.TOKEN is not None:
            self.set_settings(dataforsyningen_token=self.TOKEN)
            self.dash = tabpage.create_app(Flask("v3headertest"), client=self.client)
            self.http = self.dash.server.test_client()
            self.reset_browser()

    def ids(self):
        tree = json.loads(self.http.get(P + "_dash-layout").get_data(as_text=True))
        return {c["props"]["id"]: c for c in components(tree) if isinstance(c["props"].get("id"), str)}

    def mast_location(self, name):
        return next(m for m in self.props["masts.data"] if m["name"] == name)["location"]


class HeaderTest(Page):
    def test_config(self):
        """nuki's v3 PageConfig: the station header on, the map token read from the settings (default empty: no map)"""
        self.assertTrue(tabpage.CONFIG.station_header)
        self.assertEqual(config.settings.dataforsyningen_token, "")
        self.assertEqual(core.tabpage.pageconfig.map_token(tabpage.CONFIG), "")
        self.assertNotIn("dataforsyningen_token=", repr(config.settings))
        ids = self.ids()
        self.assertTrue(ids["station-header"]["props"]["hidden"])
        self.assertNotIn("station-map-col", ids)
        body = self.http.get(P).get_data(as_text=True)
        self.assertNotIn("stationmap.js", body)

    def test_follows_pick(self):
        """live mode: the first mast's header at once, then the picked mast's (name, coordinates); a mast without a location has no coordinates line"""
        self.visit("")
        self.assertEqual(self.header()["name"], M6)
        self.assertEqual(self.header()["coords"], header.coordinates(self.mast_location(M6)))
        self.set("mast.value", M9)
        self.assertEqual(self.header(), {"name": M9, "coords": M9_COORDS, "map": None})
        self.set("mast.value", M12)
        self.assertEqual(self.header(), {"name": M12, "coords": None, "map": None})
        self.set("mast.value", M13)
        self.assertTrue(self.header()["coords"].endswith("(approximate position)"))

    def test_link(self):
        """a link (?st=) selects its mast: the header shows it"""
        self.visit("?st=" + M9)
        self.assertEqual(self.header()["name"], M9)


class MapTest(Page):
    TOKEN = TOKEN

    def test_layout(self):
        """with a token: the map column (md 4) and the token in the map's config store; the map files linked and served under /app/nuki/v3/base/"""
        ids = self.ids()
        self.assertEqual(ids["station-map-col"]["props"]["md"], 4)
        self.assertEqual(ids["station-map-config"]["props"]["data"]["token"], TOKEN)
        body = self.http.get(P).get_data(as_text=True)
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS:
            self.assertIn(P + "base/" + name + "?m=", body)
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS + core.tabpage.MAP_IMAGES:
            self.assertEqual(self.http.get(P + "base/" + name).status_code, 200, name)

    def test_map_data(self):
        """with a token: the map's data follows the picked mast (M9: its two boreholes and the mast at three places), the other masts with a location, M12 (none) left out"""
        self.visit("")
        self.assertEqual(self.header()["map"]["station"], M6)
        self.set("mast.value", M9)
        data = self.header()["map"]
        self.assertEqual(data["station"], M9)
        self.assertEqual({m["label"] for m in data["current"]}, {M9})
        self.assertEqual(sorted(i for m in data["current"] for i in m["installations"]),
                         ["NUKI-SIS-M9-MAST", "SIS2024-03", "SIS2026-02"])
        others = [m["label"] for m in data["others"]]
        self.assertNotIn(M9, others)
        self.assertNotIn(M12, others)
        self.assertEqual(sorted(others), sorted(m["name"] for m in self.props["masts.data"]
                                                if m["name"] != M9 and m.get("location")))
        self.set("mast.value", M12)
        self.assertEqual(self.header(), {"name": M12, "coords": None, "map": None})     # the map column hidden

    def test_token_not_logged(self):
        """the token is never logged: making the page, the page load, a pick"""
        records = []

        class Keep(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        root, handler = logging.getLogger(), Keep(level=logging.DEBUG)
        old = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            self.dash = tabpage.create_app(Flask("v3headerlog"), client=self.client)
            self.http = self.dash.server.test_client()
            self.reset_browser()
            self.http.get(P)
            self.visit("")
            self.set("mast.value", M9)
        finally:
            root.removeHandler(handler)
            root.setLevel(old)
        self.assertFalse([m for m in records if TOKEN in m])

    def test_no_extra_requests(self):
        """the header and its map cost no API request: the same requests as the page without a header (page load, two picks)"""
        def flow():
            self.reset_browser()
            self.visit("")
            self.set("mast.value", M9)
            self.set("mast.value", M13)
            # "end" of a request up to now is the time of the request: left out
            return sorted((path, json.dumps({k: v for k, v in p.items() if k != "end"}, sort_keys=True))
                          for path, p in list(self.server.requests))

        with_header = flow()
        self.assertEqual(self.header()["name"], M13)
        self.server.requests = []
        self.client = Client(**config.client_args(config.settings), start_thread=ManualThreads())    # empty cache
        self.dash = core.tabpage.create_app(Flask("v3noheader"), self.client,
                                            dataclasses.replace(tabpage.CONFIG, station_header=False))
        self.http = self.dash.server.test_client()
        without = flow()
        self.assertIsNone(self.header())
        self.assertEqual(with_header, without)


class V2Test(Page):
    def test_v2_links_no_map(self):
        """nuki's v2 page (/app/nuki/, core/assets/ as its assets folder) links neither the vendored map libraries nor stationmap.js"""
        import v2
        app = v2.create_app(Flask("v2nomap"), client=self.client)
        body = app.server.test_client().get("/app/nuki/").get_data(as_text=True)
        self.assertIn("profile.js", body)
        self.assertNotIn("stationmap.js", body)
        self.assertNotIn("leaflet", body)
        self.assertNotIn("proj4", body)
