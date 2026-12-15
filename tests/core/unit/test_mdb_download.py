"""Names and year selection of the Excel download (core/mdb/download.py), without the API:
sheet names (at most 31 characters, unique), the filename, the year span. Moved from
tests/nuki/unit/test_v2_download.py in PLAN_tsp-tabs T1; the workbook and request tests on
the stub API stay there."""
import datetime as dt
import io
import unittest

import openpyxl

import support  # noqa: F401

from core.mdb import download


def _lg(display, ident, value=None, first="2026-01-01T00:00:00Z", last="2026-02-01T00:00:00Z"):
    return {"value": value or f"deveui:{ident}", "label": f"{display} ({ident}), {first[:10]} to {last[:10]}",
            "station": "S", "first": first, "last": last}


class NamesTest(unittest.TestCase):
    def test_sheet_names_catalogue(self):
        """sheet names of the fixture loggers: the short label, or display name + last 8 of a long deveui"""
        names = download.sheet_names([_lg("Tekbox_TBSL1_3", "feedbeefcafe0002"), _lg("CR300_M6", "12096")])
        self.assertEqual(list(names.values()), [("Tekbox_TBSL1_3 cafe0002 full", "Tekbox_TBSL1_3 cafe0002 daily"),
                                                ("CR300_M6 (12096) full", "CR300_M6 (12096) daily")])

    def test_sheet_names_limit_unique(self):
        """sheet names are at most 31 characters, unique without case, not "Info", without the characters Excel forbids, for long, equal and odd labels"""
        loggers = [_lg("A very long display name of a logger [x]", "0123456789abcdef", "v1"),
                   _lg("A very long display name of a logger [x]", "0123456789abcdef", "v2"),
                   _lg("A very long display name of a logger [y]", "fedcba9876543210", "v3"),
                   _lg("same", "1", "v4"), _lg("SAME", "1", "v5"), _lg("Info", "", "v6"),
                   {"value": "v7", "label": "x:y/z*?", "station": "S"},
                   {"value": "v8", "label": "", "station": "S"}]
        loggers[5]["label"] = "Info"
        names = download.sheet_names(loggers)
        flat = [n for pair in names.values() for n in pair]
        self.assertEqual(len(flat), 2 * len(loggers))
        for n in flat:
            self.assertLessEqual(len(n), 31, n)
            self.assertNotRegex(n, r"[\[\]:*?/\\]")
            self.assertTrue(n.endswith((" full", " daily")))
        lowered = [n.lower() for n in flat] + ["info"]
        self.assertEqual(len(set(lowered)), len(lowered))
        # and openpyxl accepts them in one workbook
        wb = openpyxl.Workbook(write_only=True)
        for n in ["Info"] + flat:
            wb.create_sheet(n)
        wb.save(io.BytesIO())

    def test_filename(self):
        """filename nuki_<mast>_<from>-<to>.xlsx with safe characters only"""
        self.assertEqual(download.filename("NUKI-SIS-M6", 2025, 2026), "nuki_NUKI-SIS-M6_2025-2026.xlsx")
        self.assertEqual(download.filename("Mast 9 / Ø ../x", 2024, 2024), "nuki_Mast_9_x_2024-2024.xlsx")
        self.assertEqual(download.filename("", 2024, 2025), "nuki_mast_2024-2025.xlsx")

    def test_page_wording(self):
        """a page's own download wording (PLAN_tsp-tabs T5): the file name's prefix, the workbook's title and station row; the default is nuki's"""
        self.assertEqual(download.filename("QAA2017-03", 2021, 2022, "tsp"), "tsp_QAA2017-03_2021-2022.xlsx")
        self.assertEqual(download.NUKI, download.Wording("nuki", download.texts.XLSX_TITLE, download.texts.XLSX_MAST))
        wording = download.Wording("tsp", "TSP export", "Station")
        content = download.workbook("QAA2017-03", 2021, 2022, [], [], dt.datetime(2026, 12, 15), wording)
        rows = list(openpyxl.load_workbook(io.BytesIO(content), read_only=True)["Info"].iter_rows(values_only=True))
        self.assertEqual(rows[0][0], "TSP export")
        self.assertEqual(rows[1][:2], ("Station", "QAA2017-03"))
        content = download.workbook("NUKI-SIS-M6", 2025, 2026, [], [], dt.datetime(2026, 12, 15))
        rows = list(openpyxl.load_workbook(io.BytesIO(content), read_only=True)["Info"].iter_rows(values_only=True))
        self.assertEqual((rows[0][0], rows[1][0]), (download.texts.XLSX_TITLE, download.texts.XLSX_MAST))

    def test_years(self):
        """year span and loggers in the years: calendar years clipped to each logger's period"""
        a = _lg("A", "1", first="2024-10-14T00:00:00Z", last="2024-10-18T21:00:00Z")
        b = _lg("B", "2", first="2025-12-30T00:00:00Z", last="2026-10-05T21:00:00Z")
        self.assertEqual(download.year_span([a, b]), (2024, 2026))
        self.assertIsNone(download.year_span([]))
        self.assertEqual(download.in_years([a, b], 2026, 2026), [(b, dt.date(2026, 1, 1), dt.date(2026, 10, 5))])
        self.assertEqual(download.in_years([a, b], 2024, 2025),
                         [(a, dt.date(2024, 10, 14), dt.date(2024, 10, 18)),
                          (b, dt.date(2025, 12, 30), dt.date(2025, 12, 31))])
        self.assertEqual(download.in_years([a, b], 2023, 2023), [])
