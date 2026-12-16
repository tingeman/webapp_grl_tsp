"""Unit tests of the station header of the tab page (core/tabpage/cards/header.py; PLAN_station-map
T3, T4): the coordinates line, the headline, the map's markers (pure functions, no Dash), and a
page with and without ``PageConfig.station_header`` and a map token (a stub client, no HTTP,
no app settings): the header's components, the map's files under the page's prefix, the token
only in the page.

Each test's docstring is its name in the test output ("unit: tabpage_header: <docstring>")."""
import json
import logging
import unittest

import support  # noqa: F401  (sets up sys.path)

from flask import Flask  # noqa: E402

import core.tabpage  # noqa: E402
from core.tabpage import PageConfig, texts  # noqa: E402
from core.tabpage.cards import header  # noqa: E402

PREFIX = "/app/other/tabs/"
TOKEN = "test-token-0123456789abcdef"


def loc(lat, lon, elevation=None, quality=None):
    return {"lat": lat, "lon": lon, "elevation": elevation, "position_quality": quality}


A = loc(66.939471, -53.673214, 25.4, "GNSS Fixed")
B = loc(66.94055, -53.66498, 17.6, "GNSS Fixed")
OTHER = loc(70.6012, -52.1187, 41.0, "GNSS Code")
MASTS = [
    {"name": "ST-A", "label": "ST-A · Site A", "station_identifiers": ["ST-A"], "location": A},
    {"name": "ST-B", "station_identifiers": ["ST-B"], "location": OTHER},
    {"name": "ST-C", "station_identifiers": ["ST-C"], "location": None},
    {"name": "ST-D", "station_identifiers": ["ST-D"]},
]


def model(location=A, installations=None):
    if installations is None:
        installations = [{"identifier": "BH-1", "label": "BH-1", "location": A},
                         {"identifier": "BH-2", "label": "Borehole 2", "location": A},
                         {"identifier": "MAST-1", "label": "MAST-1", "location": B}]
    return {"station": "ST-A", "location": location, "installations": installations, "devices": [], "series": []}


class StubClient:
    def masts(self):
        return [dict(m) for m in MASTS]

    def mast(self, name):
        return None


def config(**kw):
    values = dict(url_prefix=PREFIX, page_title="Other page", title="Other title",
                  preselect_station=False)
    values.update(kw)
    return PageConfig(**values)


def components(node):
    if isinstance(node, list):
        for item in node:
            yield from components(item)
    elif isinstance(node, dict):
        if "props" in node:
            yield node
            for value in node["props"].values():
                yield from components(value)
        else:
            for value in node.values():
                yield from components(value)


class CoordinatesTest(unittest.TestCase):
    def test_format(self):
        """coordinates: 5 decimals, N/S and E/W, WGS84, the elevation rounded to whole metres"""
        self.assertEqual(header.coordinates(A), "66.93947° N, 53.67321° W (WGS84), 25 m a.s.l.")
        self.assertEqual(header.coordinates(loc(-12.345678, 45.0000049, 0.4)),
                         "12.34568° S, 45.00000° E (WGS84), 0 m a.s.l.")

    def test_no_elevation(self):
        """coordinates: no elevation part without an elevation"""
        self.assertEqual(header.coordinates(loc(66.9, -53.6)), "66.90000° N, 53.60000° W (WGS84)")

    def test_approximate(self):
        """coordinates: the note "approximate position" for the qualities Approximate and Unknown only"""
        for quality in ("Approximate", "Unknown"):
            self.assertTrue(header.coordinates(loc(66.9, -53.6, None, quality)).endswith(texts.COORDS_APPROXIMATE))
        for quality in ("Digitized", "GNSS Code", "GNSS Fixed", "GNSS Differential", None):
            self.assertNotIn(texts.COORDS_APPROXIMATE, header.coordinates(loc(66.9, -53.6, 3.0, quality)))

    def test_no_location(self):
        """coordinates: None without a location"""
        self.assertIsNone(header.coordinates(None))
        self.assertIsNone(header.coordinates({}))


class HeaderValuesTest(unittest.TestCase):
    def test_headline(self):
        """the headline: the entry's label, else its name, else the station identifier; None without a model"""
        self.assertEqual(header.headline(model(), MASTS), "ST-A · Site A")
        self.assertEqual(header.headline(dict(model(), station="ST-B"), MASTS), "ST-B")
        self.assertEqual(header.headline(dict(model(), station="ST-X"), MASTS), "ST-X")
        self.assertIsNone(header.headline(None, MASTS))

    def test_values(self):
        """the header's outputs: hidden without a model; name, coordinates (the station's, else the first installation's), no description; no coordinates line without any location"""
        self.assertEqual(header.values(None, MASTS, False), (True, None, None, True, None, True))
        hidden, name, coords, coords_hidden, description, description_hidden = header.values(model(), MASTS, False)
        self.assertEqual((hidden, name, coords_hidden, description, description_hidden),
                         (False, "ST-A · Site A", False, None, True))
        self.assertEqual(coords, header.coordinates(A))
        self.assertEqual(header.values(model(location=None), MASTS, False)[2], header.coordinates(A))   # BH-1's
        nowhere = model(location=None, installations=[{"identifier": "BH-1", "label": "BH-1", "location": None}])
        self.assertEqual(header.values(nowhere, MASTS, False)[1:4], ("ST-A · Site A", None, True))

    def test_values_map(self):
        """with a map: the markers and the column shown; without a location the column hidden and no data"""
        out = header.values(model(), MASTS, True)
        self.assertEqual(out[6], header.markers(model(), MASTS))
        self.assertEqual(out[7], header.MAP_COL)
        nowhere = model(location=None, installations=[{"identifier": "BH-1", "label": "BH-1", "location": None}])
        out = header.values(nowhere, MASTS, True)
        self.assertIsNone(out[6])
        self.assertIn(header.MAP_HIDDEN, out[7].split())
        out = header.values(None, MASTS, True)
        self.assertIsNone(out[6])
        self.assertIn(header.MAP_HIDDEN, out[7].split())


class MarkersTest(unittest.TestCase):
    def test_current_grouped(self):
        """markers: one per distinct installation location, labelled with the station's name, with the installations there (shared ones listed together, in order)"""
        data = header.markers(model(), MASTS)
        self.assertEqual(data["station"], "ST-A")
        self.assertEqual(data["current"], [
            {"lat": A["lat"], "lon": A["lon"], "label": "ST-A", "installations": ["BH-1", "Borehole 2"]},
            {"lat": B["lat"], "lon": B["lon"], "label": "ST-A", "installations": ["MAST-1"]},
        ])

    def test_station_only(self):
        """markers: the station's own location (labelled with the station) when no installation has one; none without any location"""
        data = header.markers(model(installations=[]), MASTS)
        self.assertEqual(data["current"], [{"lat": A["lat"], "lon": A["lon"], "label": "ST-A", "installations": []}])
        data = header.markers(model(location=None, installations=[{"identifier": "X", "label": "X", "location": None}]),
                              MASTS)
        self.assertEqual(data["current"], [])

    def test_others(self):
        """markers: the other stations of the catalogue with a location (label, else name), not the current one, those without a location left out"""
        data = header.markers(model(), MASTS)
        self.assertEqual(data["others"], [{"lat": OTHER["lat"], "lon": OTHER["lon"], "label": "ST-B", "station": "ST-B"}])
        data = header.markers(dict(model(), station="ST-B"), MASTS)
        self.assertEqual(data["others"], [{"lat": A["lat"], "lon": A["lon"], "label": "ST-A · Site A", "station": "ST-A"}])
        self.assertIsNone(header.markers(None, MASTS))


class PageTest(unittest.TestCase):
    def make(self, **kw):
        self.dash = core.tabpage.create_app(Flask("header_test"), StubClient(), config(**kw))
        self.http = self.dash.server.test_client()
        tree = self.http.get(PREFIX + "_dash-layout").get_json()
        self.tree = tree
        return {c["props"]["id"]: c for c in components(tree) if isinstance(c["props"].get("id"), str)}

    def show_header_outputs(self):
        return [k for k, cb in self.dash.callback_map.items()
                if getattr(cb.get("callback"), "__name__", None) == "show_header"]

    def test_default_off(self):
        """PageConfig: no station header by default (no header components, no header callback, no map files linked)"""
        cfg = config()
        self.assertFalse(cfg.station_header)
        self.assertEqual(cfg.map_token, "")
        ids = self.make(map_token=TOKEN)        # a token alone gives nothing
        self.assertFalse([i for i in ids if i.startswith(("station-header", "station-name", "station-map"))])
        self.assertEqual(self.show_header_outputs(), [])
        body = self.http.get(PREFIX).get_data(as_text=True)
        self.assertNotIn("leaflet", body)
        self.assertNotIn("stationmap.js", body)
        self.assertNotIn(TOKEN, json.dumps(self.tree))

    def test_header_without_token(self):
        """station_header without a token: the header (hidden) at the top of the tabs' box, before the tabs; no map column, no map stores, no map files linked"""
        ids = self.make(station_header=True)
        self.assertTrue(ids["station-header"]["props"]["hidden"])
        for i in ("station-name", "station-coords", "station-description"):
            self.assertIn(i, ids)
        self.assertTrue(ids["station-description"]["props"]["hidden"])
        for i in ("station-map-col", "station-map", "station-map-config", "station-map-data"):
            self.assertNotIn(i, ids)
        order = [c["props"].get("id") for c in components(self.tree)]
        self.assertLess(order.index("station-header"), order.index("tabs"))
        card = next(c for c in components(self.tree)
                    if c["type"] == "CardBody" and "tabs" in [x["props"].get("id") for x in components(c["props"]["children"])])
        self.assertIn("station-header", [x["props"].get("id") for x in components(card["props"]["children"])])
        self.assertEqual(len(self.show_header_outputs()), 1)
        self.assertNotIn("station-map-data", self.show_header_outputs()[0])
        body = self.http.get(PREFIX).get_data(as_text=True)
        self.assertNotIn("leaflet", body)
        self.assertNotIn("stationmap.js", body)

    def test_header_with_token(self):
        """station_header with a token: the map column (col-md-4, hidden until a station with a location is loaded), the token in the map's config store, the map's files linked under the page's prefix"""
        ids = self.make(station_header=True, map_token=TOKEN)
        col = ids["station-map-col"]
        self.assertEqual((col["props"].get("md"), col["props"].get("xs")), (4, 12))
        self.assertIn(header.MAP_HIDDEN, col["props"]["className"].split())
        self.assertEqual(ids["station-map-config"]["props"]["data"],
                         {"token": TOKEN, "attribution": texts.MAP_ATTRIBUTION})
        self.assertIn("station-map", ids)
        self.assertIn("station-map-data", self.show_header_outputs()[0])
        body = self.http.get(PREFIX).get_data(as_text=True)
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS:
            self.assertRegex(body, PREFIX + "base/" + name.replace(".", r"\.") + r"\?m=\d+")
        # Leaflet before proj4leaflet before the map script, all after the page's base files
        positions = [body.index(PREFIX + "base/" + n) for n in core.tabpage.MAP_SCRIPTS]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(body.index(PREFIX + "base/profile.js"), positions[0])
        self.assertNotIn(TOKEN, body)       # only in the layout (the store), not in the HTML
        # a token given as a function, read once
        calls = []
        ids = self.make(station_header=True, map_token=lambda: calls.append(1) or f"  {TOKEN} ")
        self.assertEqual(ids["station-map-config"]["props"]["data"]["token"], TOKEN)
        self.assertTrue(calls)

    def test_files_served(self):
        """the map's files (Leaflet's js, css and images, proj4, proj4leaflet, stationmap.js) are served under <prefix>base/ (also without a token); other vendor paths 404"""
        self.make()
        for name in core.tabpage.MAP_STYLESHEETS + core.tabpage.MAP_SCRIPTS + core.tabpage.MAP_IMAGES:
            r = self.http.get(PREFIX + "base/" + name)
            self.assertEqual(r.status_code, 200, name)
            self.assertEqual(r.get_data(), (core.tabpage.BASE_ASSETS / name).read_bytes(), name)
        for name in ("vendor/leaflet-1.9.4/LICENSE", "vendor/", "stationmap.css",
                     "vendor/leaflet-draw-1.0.4/leaflet.draw.js"):
            self.assertEqual(self.http.get(PREFIX + "base/" + name).status_code, 404, name)

    def test_vendor_licences(self):
        """the vendored libraries keep their licence files (core/assets/vendor/)"""
        vendor = core.tabpage.BASE_ASSETS / "vendor"
        for path in ("leaflet-1.9.4/LICENSE", "proj4-2.22.0/LICENSE.md", "proj4leaflet-1.0.2/LICENSE"):
            self.assertTrue((vendor / path).is_file(), path)
        self.assertIn("Leaflet 1.9.4", (vendor / "leaflet-1.9.4/leaflet.js").read_text(encoding="utf-8")[:300])

    def test_token_not_in_repr(self):
        """the token is not in the PageConfig's repr (so a logged config never shows it)"""
        cfg = config(station_header=True, map_token=TOKEN)
        self.assertNotIn(TOKEN, repr(cfg))

    def test_token_not_logged(self):
        """making a page with a token logs nothing with the token"""
        records = []

        class Keep(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler, root = Keep(level=logging.DEBUG), logging.getLogger()
        old = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            self.make(station_header=True, map_token=TOKEN)
            self.http.get(PREFIX)
        finally:
            root.removeHandler(handler)
            root.setLevel(old)
        self.assertFalse([m for m in records if TOKEN in m])


if __name__ == "__main__":
    unittest.main()
