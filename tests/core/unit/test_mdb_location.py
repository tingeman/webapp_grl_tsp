"""The locations of stations and installations in the metadata (core/mdb/api_client.py
``location``, ``station_locations``, the "location" of ``station_model``; PLAN_station-map T2),
on metadata built here (no API): valid, null, missing and malformed locations, the
installations' effective location (own, else the station's)."""
import json
import unittest

import support  # noqa: F401

from core.mdb import api_client
from core.mdb.api_client import location, station_locations

GOOD = {"lat": 66.9394712, "lon": -53.6732101, "elevation": 25.0, "position_quality": "GNSS Fixed"}
OWN = {"lat": 66.95, "lon": -53.7, "elevation": None, "position_quality": "Approximate"}


def station(ident, where="absent", installations=()):
    s = {"id": 1, "identifier": ident, "name": ident, "installations": list(installations)}
    if where != "absent":
        s["location"] = where
    return s


def installation(ident, kind="borehole", where="absent"):
    i = {"identifier": ident, "kind": kind, "name": None}
    if where != "absent":
        i["location"] = where
    return i


class LocationTest(unittest.TestCase):
    def test_valid(self):
        """a valid location is kept as lat, lon, elevation, position_quality (floats and the API's text)"""
        self.assertEqual(location({"location": GOOD}), GOOD)
        got = location({"location": {"lat": 66, "lon": -53, "elevation": 3, "position_quality": "GNSS Code"}})
        self.assertEqual(got, {"lat": 66.0, "lon": -53.0, "elevation": 3.0, "position_quality": "GNSS Code"})
        self.assertIsInstance(got["lat"], float)
        self.assertEqual(json.loads(json.dumps(got)), got)

    def test_optional_fields(self):
        """elevation and position_quality may be null or missing; malformed ones become None, the location stays"""
        expect = {"lat": 66.9, "lon": -53.6, "elevation": None, "position_quality": None}
        for extra in ({}, {"elevation": None, "position_quality": None},
                      {"elevation": "25 m", "position_quality": 3}, {"elevation": float("nan"), "position_quality": ""},
                      {"elevation": True, "position_quality": "  "}):
            with self.subTest(extra=extra):
                self.assertEqual(location({"location": {"lat": 66.9, "lon": -53.6, **extra}}), expect)

    def test_null_and_missing(self):
        """no "location" key (an older API), null, or a non-dict entry: None"""
        self.assertIsNone(location({"identifier": "X"}))
        self.assertIsNone(location({"location": None}))
        self.assertIsNone(location(None))
        self.assertIsNone(location("bad"))

    def test_malformed(self):
        """lat/lon missing, not numbers, not finite or out of range: None, never an error"""
        for raw in ([], "66.9,-53.6", {}, {"lat": 66.9}, {"lon": -53.6}, {"lat": None, "lon": -53.6},
                    {"lat": "66.9", "lon": "-53.6"}, {"lat": True, "lon": -53.6}, {"lat": 66.9, "lon": [1]},
                    {"lat": float("nan"), "lon": -53.6}, {"lat": 66.9, "lon": float("inf")},
                    {"lat": 90.5, "lon": -53.6}, {"lat": -91, "lon": 0}, {"lat": 66.9, "lon": 180.1},
                    {"lat": 66.9, "lon": -200}):
            with self.subTest(raw=raw):
                self.assertIsNone(location({"location": raw}))

    def test_range_limits(self):
        """the range limits themselves are valid (lat ±90, lon ±180)"""
        for lat, lon in ((-90, 180), (90, -180), (0, 0)):
            with self.subTest(lat=lat, lon=lon):
                got = location({"location": {"lat": lat, "lon": lon}})
                self.assertEqual((got["lat"], got["lon"]), (float(lat), float(lon)))

    def test_station_locations(self):
        """station_locations: identifier -> location or None; stations without identifier and bad payloads skipped"""
        meta = {"stations": [station("A", GOOD), station("B", None), station("C"), station("D", {"lat": "x"}),
                             {"name": "no identifier", "location": GOOD}, "bad"]}
        self.assertEqual(station_locations(meta), {"A": GOOD, "B": None, "C": None, "D": None})
        self.assertEqual(station_locations({}), {})
        self.assertEqual(station_locations({"stations": None}), {})
        self.assertEqual(station_locations(None), {})


class StationModelLocationTest(unittest.TestCase):
    def test_station_and_installations(self):
        """station_model: the station's location, each installation its own, else the station's"""
        meta = {"stations": [station("S", GOOD, [installation("S-BH", where=OWN),
                                                 installation("S-MAST", "mast", where=GOOD),
                                                 installation("S-OLD", "mast")])]}
        m = api_client.station_model(meta, "S")
        self.assertEqual(m["location"], GOOD)
        self.assertEqual({i["identifier"]: i["location"] for i in m["installations"]},
                         {"S-BH": OWN, "S-MAST": GOOD, "S-OLD": GOOD})

    def test_installation_fallback(self):
        """an installation location that is null or malformed gets the station's"""
        meta = {"stations": [station("S", GOOD, [installation("A", where=None),
                                                 installation("B", where={"lat": 200, "lon": 0})])]}
        m = api_client.station_model(meta, "S")
        self.assertEqual([i["location"] for i in m["installations"]], [GOOD, GOOD])

    def test_no_station_location(self):
        """a station without a location: None; its installations keep their own or get None"""
        meta = {"stations": [station("S", None, [installation("A", where=OWN), installation("B")])]}
        m = api_client.station_model(meta, "S")
        self.assertIsNone(m["location"])
        self.assertEqual({i["identifier"]: i["location"] for i in m["installations"]}, {"A": OWN, "B": None})

    def test_older_api(self):
        """metadata without any "location" key (an older API): every location None, the model as before"""
        meta = {"stations": [station("S", installations=[installation("A")])]}
        m = api_client.station_model(meta, "S")
        self.assertIsNone(m["location"])
        self.assertIsNone(m["installations"][0]["location"])
        self.assertIsNone(api_client.station_model({"stations": []}, "S")["location"])


if __name__ == "__main__":
    unittest.main()
