"""Unit tests of the tab page's query string (core/tabpage/query.py, PLAN_tsp-tabs T3): parse,
build, the comparison of loads and the station of a dropdown entry. Plain functions: no Dash,
no HTTP. The page's use of them is tested in tests/nuki/unit/test_v3_load.py.

Each test's docstring is its name in the test output ("unit: tabpage_query: <docstring>")."""
import unittest

import support  # noqa: F401  (sets up sys.path)

from core.tabpage import query  # noqa: E402

FULL = {"st": "NUKI-SIS-M9", "logger": "all:NUKI-SIS-M9", "from": "2024-10-14", "to": "2026-09-23",
        "res": "daily", "in": "SIS2024-03"}
FULL_Q = "?st=NUKI-SIS-M9&logger=all:NUKI-SIS-M9&from=2024-10-14&to=2026-09-23&res=daily&in=SIS2024-03"


class ParseTest(unittest.TestCase):
    def test_full(self):
        """parse: every known parameter, with or without the leading ?"""
        self.assertEqual(query.parse(FULL_Q), FULL)
        self.assertEqual(query.parse(FULL_Q[1:]), FULL)

    def test_empty(self):
        """parse: None, "", "?" and a query of unknown parameters give {}"""
        for search in (None, "", "?", "?x=1&foo=bar", "?st=&in="):
            self.assertEqual(query.parse(search), {}, search)

    def test_station_only(self):
        """parse: only the station (the rest takes the page's defaults)"""
        self.assertEqual(query.parse("?st=QAA2017-03"), {"st": "QAA2017-03"})

    def test_n_parsed_not_written(self):
        """parse keeps n (the QR codes' legacy form, as given); build never writes it"""
        self.assertEqual(query.parse("?n=qaa2017-03"), {"n": "qaa2017-03"})
        self.assertEqual(query.build({"st": "A", "n": "qaa2017-03"}), "?st=A")

    def test_bad_values_left_out(self):
        """parse: a date that is not YYYY-MM-DD or not a day, a res other than daily/full are left out; res is case-insensitive"""
        self.assertEqual(query.parse("?st=A&from=2024-13-01&to=20240101&res=hourly"), {"st": "A"})
        self.assertEqual(query.parse("?st=A&from=2024-02-30"), {"st": "A"})
        self.assertEqual(query.parse("?st=A&res=FULL")["res"], "full")
        self.assertEqual(query.parse("?st=A&from=2024-01-01T00:00:00"), {"st": "A"})

    def test_from_after_to(self):
        """parse: from after to: both left out"""
        self.assertEqual(query.parse("?st=A&from=2025-01-01&to=2024-01-01"), {"st": "A"})
        self.assertEqual(query.parse("?st=A&from=2024-01-01&to=2024-01-01"),
                         {"st": "A", "from": "2024-01-01", "to": "2024-01-01"})

    def test_first_wins_and_decoding(self):
        """parse: the first of a repeated parameter; percent-encoding and + decoded; surrounding spaces stripped"""
        self.assertEqual(query.parse("?st=A&st=B")["st"], "A")
        self.assertEqual(query.parse("?logger=all%3ANUKI-SIS-M9&st=X")["logger"], "all:NUKI-SIS-M9")
        self.assertEqual(query.parse("?st=My+station%20")["st"], "My station")


class BuildTest(unittest.TestCase):
    def test_full(self):
        """build: the parameters in the order st, logger, from, to, res, in; colons kept"""
        self.assertEqual(query.build(FULL), FULL_Q)
        self.assertEqual(query.build(dict(reversed(list(FULL.items())))), FULL_Q)

    def test_round_trip(self):
        """parse(build(state)) == state, also with characters that need encoding"""
        state = dict(FULL, st="A B&C=D", logger="serial:A B:12/3")
        self.assertEqual(query.parse(query.build(state)), state)
        self.assertEqual(query.build(query.parse(FULL_Q)), FULL_Q)

    def test_missing_and_extra(self):
        """build: empty and missing values left out, other keys ignored; without a station ""."""
        self.assertEqual(query.build({"st": "A", "logger": None, "in": "", "mast": "M"}), "?st=A")
        self.assertEqual(query.build({"logger": "x"}), "")
        self.assertEqual(query.build(None), "")


class LoadTest(unittest.TestCase):
    def test_same_load(self):
        """same_load: the station, logger, period and Daily/Full count, in (the tab) and other keys do not; dates compared as days"""
        a = dict(FULL)
        self.assertTrue(query.same_load(a, dict(a, **{"in": None, "mast": "x"})))
        self.assertTrue(query.same_load(a, dict(a, **{"from": "2024-10-14T00:00:00"})))
        for key, value in (("st", "B"), ("logger", "x"), ("from", "2024-10-15"), ("to", "2026-09-22"),
                           ("res", "full")):
            self.assertFalse(query.same_load(a, dict(a, **{key: value})), key)
        self.assertTrue(query.same_load(None, None))
        self.assertFalse(query.same_load(a, None))
        self.assertFalse(query.same_load(None, a))

    def test_load_part(self):
        """load_part: only st, logger, from, to, res"""
        self.assertEqual(query.load_part(dict(FULL, mast="M")),
                         {k: FULL[k] for k in ("st", "logger", "from", "to", "res")})

    def test_day(self):
        """day: YYYY-MM-DD of a date or date-time text, None for anything else"""
        self.assertEqual(query.day("2024-10-14T00:00:00"), "2024-10-14")
        self.assertEqual(query.day("2024-10-14"), "2024-10-14")
        for value in (None, "", "2024-13-14", "soon"):
            self.assertIsNone(query.day(value), value)


class StationTest(unittest.TestCase):
    ENTRIES = [{"name": "Mast 6", "station_identifiers": ["NUKI-SIS-M6"]},
               {"name": "Mast 9", "station_identifiers": ["NUKI-SIS-M9", "OLD-M9"]},
               {"name": "Nothing", "station_identifiers": []}]

    def test_station_of(self):
        """station_of: an entry's first station identifier (None without one)"""
        self.assertEqual(query.station_of(self.ENTRIES[1]), "NUKI-SIS-M9")
        self.assertIsNone(query.station_of(self.ENTRIES[2]))
        self.assertIsNone(query.station_of(None))

    def test_entry_for(self):
        """entry_for: the entry with a station identifier (any of its stations, case ignored), None for anything else"""
        self.assertEqual(query.entry_for(self.ENTRIES, "NUKI-SIS-M9")["name"], "Mast 9")
        self.assertEqual(query.entry_for(self.ENTRIES, "nuki-sis-m9")["name"], "Mast 9")
        self.assertEqual(query.entry_for(self.ENTRIES, "old-m9")["name"], "Mast 9")
        for st in ("Mast 9", "NUKI-SIS", "", None):
            self.assertIsNone(query.entry_for(self.ENTRIES, st), st)
        self.assertIsNone(query.entry_for(None, "NUKI-SIS-M9"))


if __name__ == "__main__":
    unittest.main()
