"""Unit tests of the links into the tab page (core/tabpage/links.py, PLAN_tsp-tabs T4,
"Resolving `st`, `in` and `n`"): plain functions, no Dash, no HTTP. The metadata is a small
v1 metadata dict made here (the shape of dtu_sus_monitoring_db's GET /api/v1/metadata:
stations with "previous_identifiers" and "installations"); the page's use of it is tested in
tests/nuki/unit/test_v3_links.py.

Each test's docstring is its name in the test output ("unit: links: <docstring>")."""
import unittest

import support  # noqa: F401  (sets up sys.path)

from core.tabpage import links, query, texts  # noqa: E402


def station(ident, installations=(), previous=()):
    return {"identifier": ident, "name": ident, "previous_identifiers": list(previous), "projects": [],
            "installations": [dict(identifier=i, kind=k, name=None, commissioned_at=None,
                                   decommissioned_at=None, previous_identifiers=list(p), details={})
                              for i, k, p in installations]}


META = {"stations": [
    # station and its borehole share the identifier (most TSP boreholes)
    station("QAA2017-03", [("QAA2017-03", "borehole", ())]),
    # SIS2021-01: an installation of GIOS-SIS and an old identifier of that station
    station("GIOS-SIS", [("SIS2021-01", "borehole", ("SIS-OLD-BH",))], previous=("SIS2021-01",)),
    # two boreholes and a mast
    station("ILU2020-01", [("ILU2020-01", "borehole", ()), ("ILU2020-02", "borehole", ()),
                           ("ILU-MAST", "mast", ())]),
    # renamed station
    station("KAN2015-01", [("KAN2015-01", "borehole", ())], previous=("KANG-OLD",)),
    # in the metadata, not on the page
    station("NUKI-SIS-M9", [("SIS2024-03", "borehole", ())]),
]}
# the page's station list: one station per entry (tsp), names as the dropdown shows them
ENTRIES = [{"name": s, "station_identifiers": [s]}
           for s in ("QAA2017-03", "GIOS-SIS", "ILU2020-01", "KAN2015-01")]


def resolve(search, entries=ENTRIES, meta=META):
    return links.resolve(query.parse(search), entries, meta)


class ResolveTest(unittest.TestCase):
    def test_no_link(self):
        """a query without st, in or n: unchanged, no note"""
        q = {"res": "full"}
        self.assertEqual(links.resolve(q, ENTRIES, META), (q, None))
        self.assertFalse(links.is_link(q))
        self.assertTrue(links.is_link({"n": "x"}))

    def test_st(self):
        """st: the station, no tab asked for, the other parameters kept"""
        self.assertEqual(resolve("?st=ILU2020-01&res=full"), ({"st": "ILU2020-01", "res": "full"}, None))

    def test_in(self):
        """in: the installation's station and the installation"""
        self.assertEqual(resolve("?in=ILU2020-02"), ({"st": "ILU2020-01", "in": "ILU2020-02"}, None))
        self.assertEqual(resolve("?st=ILU2020-01&in=ILU-MAST"), ({"st": "ILU2020-01", "in": "ILU-MAST"}, None))

    def test_in_disagrees_with_st(self):
        """in with a disagreeing st: in wins, with a note naming both"""
        q, note = resolve("?st=QAA2017-03&in=ILU2020-02")
        self.assertEqual(q, {"st": "ILU2020-01", "in": "ILU2020-02"})
        self.assertEqual(note, texts.LINK_MISMATCH.format(installation="ILU2020-02", station="ILU2020-01",
                                                          asked="QAA2017-03"))

    def test_unknown_in_with_st(self):
        """an unknown in with a known st: the station, with the not-found note for in"""
        self.assertEqual(resolve("?st=QAA2017-03&in=NOPE"),
                         ({"st": "QAA2017-03"}, texts.LINK_NOT_FOUND.format(name="NOPE")))

    def test_n_station_with_borehole(self):
        """n as a station with its borehole of the same identifier: that station and that tab"""
        self.assertEqual(resolve("?n=QAA2017-03"), ({"st": "QAA2017-03", "in": "QAA2017-03"}, None))

    def test_n_installation(self):
        """n as an installation whose station has another identifier: SIS2021-01 -> GIOS-SIS, tab SIS2021-01 (also an old station identifier: the station first, then its installation)"""
        self.assertEqual(resolve("?n=SIS2021-01"), ({"st": "GIOS-SIS", "in": "SIS2021-01"}, None))
        meta = {"stations": [dict(META["stations"][1], previous_identifiers=[])]}
        self.assertEqual(resolve("?n=SIS2021-01", meta=meta), ({"st": "GIOS-SIS", "in": "SIS2021-01"}, None))

    def test_n_old_identifiers(self):
        """n as an old station identifier: the current station (no tab of that name); an old installation identifier: its current one"""
        self.assertEqual(resolve("?n=KANG-OLD"), ({"st": "KAN2015-01"}, None))
        self.assertEqual(resolve("?n=sis-old-bh"), ({"st": "GIOS-SIS", "in": "SIS2021-01"}, None))
        self.assertEqual(resolve("?st=kang-old"), ({"st": "KAN2015-01"}, None))

    def test_lower_case(self):
        """lower case (the DTU server lowercases the QR codes' query): n=qaa2017-03 -> st=QAA2017-03, in=QAA2017-03; st and in too"""
        self.assertEqual(resolve("?n=qaa2017-03"), ({"st": "QAA2017-03", "in": "QAA2017-03"}, None))
        self.assertEqual(resolve("?in=ilu2020-02"), ({"st": "ILU2020-01", "in": "ILU2020-02"}, None))
        self.assertEqual(resolve("?st=gios-sis"), ({"st": "GIOS-SIS"}, None))

    def test_two_boreholes_and_mast(self):
        """a station with two boreholes and a mast: n = the second borehole opens that tab"""
        self.assertEqual(resolve("?n=ilu2020-02"), ({"st": "ILU2020-01", "in": "ILU2020-02"}, None))
        self.assertEqual(resolve("?n=ilu2020-01"), ({"st": "ILU2020-01", "in": "ILU2020-01"}, None))

    def test_n_ignored_with_st_or_in(self):
        """n counts only without st and in; it is dropped from the result either way"""
        self.assertEqual(resolve("?st=GIOS-SIS&n=qaa2017-03"), ({"st": "GIOS-SIS"}, None))
        self.assertEqual(resolve("?in=ILU-MAST&n=qaa2017-03"), ({"st": "ILU2020-01", "in": "ILU-MAST"}, None))

    def test_not_found(self):
        """not in the metadata: the not-found note with the name as given, nothing selected"""
        for search, name in (("?n=sis2019-02", "sis2019-02"), ("?st=NOPE", "NOPE"), ("?in=NOPE&res=full", "NOPE")):
            q, note = resolve(search)
            self.assertNotIn("st", q, search)
            self.assertNotIn("in", q, search)
            self.assertNotIn("n", q, search)
            self.assertEqual(note, texts.LINK_NOT_FOUND.format(name=name), search)
        self.assertEqual(texts.LINK_NOT_FOUND.format(name="x"), "No station or installation 'x'.")

    def test_not_on_page(self):
        """in the metadata but not in the page's station list: the not-on-page note, nothing selected"""
        for search, name in (("?st=NUKI-SIS-M9", "NUKI-SIS-M9"), ("?in=SIS2024-03", "SIS2024-03"),
                             ("?n=sis2024-03", "sis2024-03")):
            q, note = resolve(search)
            self.assertNotIn("st", q, search)
            self.assertNotIn("in", q, search)
            self.assertEqual(note, texts.LINK_NOT_ON_PAGE.format(name=name), search)
        self.assertEqual(texts.LINK_NOT_ON_PAGE.format(name="x"), "'x' is not shown on this page.")

    def test_mast_entries(self):
        """nuki's entries (a mast with its station_identifiers): st is the entry's station"""
        entries = [{"name": "Mast 9", "station_identifiers": ["NUKI-SIS-M9"]}]
        self.assertEqual(resolve("?n=nuki-sis-m9", entries), ({"st": "NUKI-SIS-M9"}, None))
        self.assertEqual(resolve("?in=sis2024-03", entries), ({"st": "NUKI-SIS-M9", "in": "SIS2024-03"}, None))

    def test_without_metadata(self):
        """without metadata (it could not be loaded): the page's stations still resolve (case ignored), installations are not found"""
        self.assertEqual(resolve("?n=gios-sis", meta=None), ({"st": "GIOS-SIS"}, None))
        self.assertEqual(resolve("?in=SIS2021-01", meta=None)[1], texts.LINK_NOT_FOUND.format(name="SIS2021-01"))

    def test_clean_form(self):
        """the resolved query builds the clean form: ?n=qaa2017-03 -> ?st=QAA2017-03&in=QAA2017-03 (no n)"""
        q, _ = resolve("?n=qaa2017-03")
        self.assertEqual(query.build(q), "?st=QAA2017-03&in=QAA2017-03")


if __name__ == "__main__":
    unittest.main()
