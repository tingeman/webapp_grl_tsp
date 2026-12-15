"""Unit tests of the join of several loggers' series ("All loggers", core/mdb/join.py and its
use in figures.py and profile.py; docs/archive/PLAN_api-v2_COMPLETE.md, T11): join by depth and series
name within one station (Tekbox -> Campbell on NUKI-SIS-M6 and 9), the
line breaks at a logger change, the change markers, and the profile's envelope. The
series come from the stub monitoring_db API (fixtures: tests/nuki/fixtures/make_fixtures.py);
the tests on series built in the test (no API) are in tests/core/unit/test_mdb_join.py. Each test's docstring is its name in the test output ("unit: v2_join:
<docstring>")."""
import unittest

from support import ApiTestCase, ManualThreads, config

from test_v2_profile import assert_envelope_as_trumpet  # noqa: E402
from core.mdb import api_client, figures, join, profile  # noqa: E402
from core.mdb.api_client import Client  # noqa: E402
from v2 import texts  # noqa: E402

TEKBOX_M6 = "deveui:feedbeefcafe0002"          # device 10, NUKI-SIS-M6, 2026-09-01..05
CAMPBELL_M6 = "serial:NUKI-SIS-M6:12096"        # device 11, NUKI-SIS-M6, 2026-10-01..05
TEKBOX_M9 = "deveui:feedbeefcafe0001"          # device 20, NUKI-SIS-M9, 2024-10-14..18
CAMPBELL_M9 = "serial:NUKI-SIS-M9:12215"       # device 30, NUKI-SIS-M9, 2026-09-19..23


class StubJoinCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.set_settings(backend_api_daily_chunk_years=3)
        self.client = Client(**config.client_args(config.settings), start_thread=ManualThreads())
        self.masts = {m["name"]: self.client.mast(m["name"]) for m in self.client.masts()}

    def parts(self, mast, kind="daily", start="2024-01-01", end="2026-10-05"):
        fetch = getattr(self.client, kind)
        return [(lg, fetch(lg["value"], start, end).series) for lg in self.masts[mast]["loggers"]]


class JoinStubTest(StubJoinCase):
    def test_join_by_depth_one_station(self):
        """NUKI-SIS-M6 daily: Tekbox and Campbell ground temperatures join by depth into 3 series of 10 days each, broken at the change"""
        joined = join.join(self.parts("NUKI-SIS-M6"))
        ground = api_client.ground_temperature(joined.series)
        self.assertEqual([s.label for s in ground], ["-0.10 m", "-0.25 m", "-0.50 m"])
        for sel in ground:
            d = sel.series.details
            self.assertEqual(d["station"], "NUKI-SIS-M6")
            self.assertEqual(d["loggers"], [TEKBOX_M6, CAMPBELL_M6])
            self.assertEqual(d["breaks"], [5])
            self.assertEqual(len(sel.series.time), 10)
            self.assertEqual(str(sel.series.time[0]), "2026-09-01")
            self.assertEqual(str(sel.series.time[-1]), "2026-10-05")
        top = ground[0].series        # Tekbox node 1 starts at -0.1, the Campbell's at -1.1
        self.assertAlmostEqual(top.max[0], -0.1, places=4)
        self.assertAlmostEqual(top.max[5], -1.1, places=4)

    def test_join_by_series_name(self):
        """NUKI-SIS-M6: battery, weather, sensor temperature join by name; Roll/Pitch and X/Y stay separate (4 angle series); heading is the Tekbox's only"""
        joined = join.join(self.parts("NUKI-SIS-M6"))
        s = joined.series

        def loggers_of(items):
            return [sel.series.details["loggers"] for sel in items]
        both = [TEKBOX_M6, CAMPBELL_M6]
        self.assertEqual(loggers_of(api_client.battery(s)), [both])
        for name in ("AirTemp", "RelHum", "BarometricPressure"):
            self.assertEqual(loggers_of(api_client.weather(s, name)), [both], name)
        self.assertEqual(loggers_of(api_client.sensor_temperature(s)), [both])
        angles = api_client.inclination(s)
        self.assertEqual(sorted(a.label for a in angles), ["PitchAngle", "RollAngle", "XAngle", "YAngle"])
        self.assertEqual(sorted(len(a.series.details["loggers"]) for a in angles), [1, 1, 1, 1])
        self.assertEqual(loggers_of(api_client.heading(s)), [[TEKBOX_M6]])
        pressure = api_client.weather(s, "BarometricPressure")[0]
        self.assertEqual(pressure.unit, "kPa")
        self.assertAlmostEqual(float(pressure.series.mean[0]), 101.3, delta=0.1)

    def test_mast9_one_station(self):
        """NUKI-SIS-M9 (one station, two loggers): the ground temperatures of both boreholes join into 3 lines broken at the logger change 2026-09-19, which names the new borehole"""
        joined = join.join(self.parts("NUKI-SIS-M9"))
        ground = api_client.ground_temperature(joined.series)
        self.assertEqual([s.label for s in ground], ["-0.10 m", "-0.25 m", "-0.50 m"])
        for sel in ground:
            d = sel.series.details
            self.assertEqual((d["station"], d["loggers"], d["breaks"]), ("NUKI-SIS-M9", [TEKBOX_M9, CAMPBELL_M9], [5]))
            self.assertEqual((str(sel.series.time[0]), str(sel.series.time[4]), str(sel.series.time[5]),
                              str(sel.series.time[-1])), ("2024-10-14", "2024-10-18", "2026-09-19", "2026-09-23"))
        self.assertEqual(len(api_client.battery(joined.series)), 1)
        self.assertEqual(joined.changes, [{
            "time": "2026-09-19T00:00:00", "logger": CAMPBELL_M9, "label": "CR300_M9 (12215)",
            "station": "NUKI-SIS-M9", "previous_label": "Tekbox_TBSL1_2 (feedbeefcafe0001)",
            "installation": "SIS2026-02", "previous_installation": "SIS2024-03"}])
        fig, _k, _ = figures.data_figure(figures.rows(joined.series), "daily", "r", changes=joined.changes)
        marks = [(a.text, a.xanchor) for a in fig.layout.annotations if a.name == "logger-change"]
        self.assertEqual(marks, [("Tekbox_TBSL1_2 (feedbeefcafe0001), borehole SIS2024-03 ◂", "right"),
                                 ("▸ CR300_M9 (12215), borehole SIS2026-02", "left")])
        self.assertEqual([s.x0 for s in fig.layout.shapes if s.name == "logger-change"], ["2026-09-19 00:00:00"])
        store = profile.store_data(ground, "all:NUKI-SIS-M9")
        self.assertNotIn("day_station", store)          # one station: no per-day station

    def test_changes(self):
        """the logger change is at the later logger's first measurement (daily: its first day; raw: its first time), labelled with its name"""
        for kind in ("daily", "raw"):
            joined = join.join(self.parts("NUKI-SIS-M6", kind, "2026-09-01", "2026-10-05"))
            self.assertEqual(joined.changes, [{"time": "2026-10-01T00:00:00", "logger": CAMPBELL_M6,
                                               "label": "CR300_M6 (12096)", "station": "NUKI-SIS-M6",
                                               "previous_label": "Tekbox_TBSL1_3 (feedbeefcafe0002)"}], kind)
        # only the Campbell has data in the range: no change
        joined = join.join(self.parts("NUKI-SIS-M6", "daily", "2026-10-01", "2026-10-05"))
        self.assertEqual(joined.changes, [])
        self.assertEqual([lg["value"] for lg in joined.loggers], [CAMPBELL_M6])

    def test_figure_markers(self):
        """data_figure of joined series: a dashed line over all rows and the logger name at each change"""
        joined = join.join(self.parts("NUKI-SIS-M6"))
        fig, keys, _ = figures.data_figure(figures.rows(joined.series), "daily", "r", changes=joined.changes)
        shapes = [s for s in fig.layout.shapes if s.name == "logger-change"]
        self.assertEqual(len(shapes), 1)
        self.assertEqual((shapes[0].x0, shapes[0].x1, shapes[0].yref, shapes[0].y0, shapes[0].y1),
                         ("2026-10-01 00:00:00", "2026-10-01 00:00:00", "paper", 0, 1))
        self.assertEqual(shapes[0].line.dash, "dash")
        labels = [a.text for a in fig.layout.annotations if a.name == "logger-change"]
        self.assertEqual(len(labels), 2)
        self.assertTrue(labels[0].endswith("◂"))
        self.assertEqual(labels[1], "▸ " + texts.CHANGE_LABEL.format(logger="CR300_M6 (12096)"))
        titles = [a.text.removesuffix(", daily mean") for a in fig.layout.annotations if a.name != "logger-change"]
        self.assertEqual(titles, [texts.ROW_GROUND, texts.ROW_AIR, texts.ROW_HUMIDITY, texts.ROW_PRESSURE,
                                  "Inclination PitchAngle", "Inclination RollAngle", "Inclination XAngle",
                                  "Inclination YAngle", texts.ROW_HEADING, texts.ROW_SENSOR_TEMPERATURE,
                                  texts.ROW_BATTERY])

    def test_profile_envelope_as_trumpet(self):
        """NUKI-SIS-M9 (one station, two loggers), profile store: the annual envelope equals trumpet.trumpet's, at the record start, between the loggers and around the logger switch"""
        joined = join.join(self.parts("NUKI-SIS-M9"))
        selected = api_client.ground_temperature(joined.series)
        store = profile.store_data(selected, "all:NUKI-SIS-M9")
        m = profile.matrices(selected)
        day = profile.day_number
        rows = list(range(len(store["keys"])))
        for d in ("2024-10-14", "2024-10-15", "2024-10-18", "2024-12-01", "2025-10-15", "2025-10-19",
                  "2026-09-18", "2026-09-19", "2026-09-21", "2026-09-23"):
            i = day(d) - store["first"]
            with self.subTest(day=d):
                assert_envelope_as_trumpet(self, store, m, i, rows)
        i = day("2025-10-19") - store["first"]          # 366 days after the Tekbox's last day
        self.assertEqual(store["valid"][i], 0)


if __name__ == "__main__":
    unittest.main()
