"""The join of several loggers' series ("All loggers", core/mdb/join.py) and its drawing
(core/mdb/figures.py), on series built here (no API): the borehole change markers and the
line breaks at a logger change. Moved from tests/nuki/unit/test_v2_join.py in PLAN_tsp-tabs
T1; the tests on the stub API's series stay there."""
import unittest

import numpy as np

import support  # noqa: F401

from core.mdb import api_client, figures, join, texts
from core.mdb.api_client import DailySeries, RawSeries


def logger(value, station, label=None):
    return {"value": value, "station": station, "label": label or f"{value} (x), 2026-01-01 to 2026-01-02"}


def daily(days, mean, name="GroundTemperature", z=-0.1, unit="C", datatype="Temperature", sensor="S1",
          **extra):
    t = np.array(days, dtype="datetime64[D]")
    m = np.array(mean, dtype=float)
    details = {"key": f"{sensor}__{name}", "timeseries_name": name, "relative_z": z, "unit": unit,
               "datatype": datatype, "sensor_name": sensor, **extra}
    return DailySeries(details=details, time=t, mean=m, min=m - 0.5, max=m + 0.5,
                       count=np.full(len(t), 8, dtype=np.int64))


def raw(times, values, name="BatteryVoltage", unit="V"):
    details = {"key": f"Battery__{name}", "timeseries_name": name, "relative_z": 4.0, "unit": unit,
               "datatype": "Voltage", "sensor_name": "BatteryVoltage"}
    return RawSeries(details=details, time=np.array(times, dtype="datetime64[ms]"),
                     value=np.array(values, dtype=float))


class BoreholeChangeTest(unittest.TestCase):
    def two(self, inst_a, inst_b, extra_b=None):
        """Two loggers of one station, ground temperature columns with the given installations"""
        def part(value, days, inst):
            extra = {"installation": inst, "role": "ground_temperature"} if inst else {}
            series = {"g": daily(days, [1.0] * len(days), **extra)}
            if extra_b is not None and value == "b":
                series["w"] = daily(days, [2.0] * len(days), name="AirTemperature", z=2.0,
                                    sensor="W", installation="NUKI-SIS-M9-MAST", role="weather")
            return logger(value, "NUKI-SIS-M9", f"{value.upper()} (1), 2026-01-01 to 2026-01-02"), series
        return [part("a", ["2026-01-01", "2026-01-02"], inst_a),
                part("b", ["2026-09-19", "2026-09-20"], inst_b)]

    def test_installation_change_named(self):
        """logger change with a new borehole: one marker whose label names the new installation, one joined line"""
        joined = join.join(self.two("SIS2024-03", "SIS2026-02"))
        self.assertEqual(joined.changes, [{"time": "2026-09-19T00:00:00", "logger": "b", "label": "B (1)",
                                           "station": "NUKI-SIS-M9", "previous_label": "A (1)",
                                           "installation": "SIS2026-02", "previous_installation": "SIS2024-03"}])
        self.assertEqual(len(joined.series), 1)
        fig, _k, _ = figures.data_figure(figures.rows(joined.series), "daily", "r", changes=joined.changes)
        marks = [a for a in fig.layout.annotations if a.name == "logger-change"]
        self.assertEqual([(a.text, a.xanchor) for a in marks],
                         [("A (1), borehole SIS2024-03 ◂", "right"),
                          ("▸ B (1), borehole SIS2026-02", "left")])
        self.assertEqual(len({(a.x, a.y, a.yanchor) for a in marks}), 1)
        self.assertEqual(len([s for s in fig.layout.shapes if s.name == "logger-change"]), 1)

    def test_same_installation_not_named(self):
        """new logger in the same borehole (NUKI-SIS-M7/13 style): label as without installations"""
        joined = join.join(self.two("SIS2024-03", "SIS2024-03"))
        self.assertEqual([c["label"] for c in joined.changes], ["B (1)"])
        self.assertNotIn("installation", joined.changes[0])
        self.assertEqual(figures.change_text(joined.changes[0]), texts.CHANGE_LABEL.format(logger="B (1)"))
        self.assertNotIn("previous_installation", joined.changes[0])
        fig, _k, _ = figures.data_figure(figures.rows(joined.series), "daily", "r", changes=joined.changes)
        self.assertEqual([a.text for a in fig.layout.annotations if a.name == "logger-change"],
                         ["A (1) ◂", "▸ B (1)"])

    def test_first_logger_no_previous(self):
        """a change without a known previous logger: only the right-hand annotation"""
        change = {"time": "2026-09-19T00:00:00", "logger": "b", "label": "B (1)", "station": "S"}
        self.assertEqual(figures.change_text_before(change), "")
        fig, _k, _ = figures.data_figure(figures.rows(join.join(self.two("X", "X")).series), "daily", "r",
                                         changes=[change])
        marks = [a for a in fig.layout.annotations if a.name == "logger-change"]
        self.assertEqual([(a.text, a.xanchor) for a in marks], [("▸ B (1)", "left")])

    def test_row_titles_on_top_of_changes(self):
        """0, 1 and 2 logger changes: the row titles come after every logger-change annotation, with an opaque background (the changes have none), and row_layout finds them by name"""
        change = {"time": "2026-09-19T00:00:00", "logger": "b", "label": "B (1)", "station": "S",
                  "previous_label": "A (1)"}
        later = dict(change, time="2026-09-20T00:00:00", label="C (1)", previous_label="B (1)")
        rows = figures.rows(join.join(self.two("X", "X")).series)
        for changes, n_marks in (([], 0), ([change], 2), ([change, later], 4)):
            with self.subTest(changes=len(changes)):
                fig, _k, _ = figures.data_figure(rows, "daily", "r", changes=changes)
                names = [a.name for a in fig.layout.annotations]
                self.assertEqual(names[:n_marks], ["logger-change"] * n_marks)
                self.assertTrue(all(n == figures.row_name(r) for n, r in zip(names[n_marks:], rows)))
                for a in fig.layout.annotations:
                    if a.name == "logger-change":
                        self.assertIsNone(a.bgcolor)
                    else:
                        self.assertEqual(a.bgcolor, figures.TITLE_BG)
                        self.assertGreater(a.borderpad, 0)
                self.assertEqual([i for _t, _k2, i in figures.row_layout(rows, fig)],
                                 list(range(n_marks, n_marks + len(rows))))
                for title, _keys, i in figures.row_layout(rows, fig):
                    self.assertTrue(fig.layout.annotations[i].text.startswith(title))

    def test_mast_installation_not_named(self):
        """a health/mast installation (weather column) is not named, only the ground temperature ones"""
        joined = join.join(self.two("SIS2024-03", "SIS2024-03", extra_b=True))
        self.assertNotIn("installation", joined.changes[0])

    def test_without_installation_field(self):
        """no installation in the column details (today's API): labels exactly as before"""
        joined = join.join(self.two(None, None))
        self.assertEqual(joined.changes, [{"time": "2026-09-19T00:00:00", "logger": "b", "label": "B (1)",
                                           "station": "NUKI-SIS-M9", "previous_label": "A (1)"}])

    def test_installation_appears_later(self):
        """the first logger has no installation, the second has: named"""
        joined = join.join(self.two(None, "SIS2026-02"))
        self.assertEqual(joined.changes[0]["installation"], "SIS2026-02")


class JoinSyntheticTest(unittest.TestCase):
    def test_daily_break_at_adjacent_change(self):
        """daily: two loggers on consecutive days still get a break (None) at the change; a single logger's line has none"""
        a = logger("a", "S")
        b = logger("b", "S")
        joined = join.join([(a, {"k": daily(["2026-01-01", "2026-01-02"], [1, 2])}),
                            (b, {"k2": daily(["2026-01-03", "2026-01-04"], [3, 4])})])
        (series,) = joined.series.values()
        d = figures.daily_trace_data(series)
        self.assertEqual(d["x"], ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-03", "2026-01-04"])
        self.assertEqual(d["mean"], [1.0, 2.0, None, 3.0, 4.0])
        self.assertEqual(d["min"][2], None)
        single = figures.daily_trace_data(daily(["2026-01-01", "2026-01-02", "2026-01-03"], [1, 2, 3]))
        self.assertEqual(single["mean"], [1.0, 2.0, 3.0])

    def test_raw_break_and_overlap(self):
        """raw: a break between the loggers' segments even when they overlap in time; each segment thinned over the window"""
        a = logger("a", "S")
        b = logger("b", "S")
        ta = ["2026-01-01T00:00", "2026-01-01T01:00", "2026-01-01T02:00"]
        tb = ["2026-01-01T01:30", "2026-01-01T03:00"]
        joined = join.join([(a, {"k": raw(ta, [1, 2, 3])}), (b, {"k": raw(tb, [4, 5])})])
        (series,) = joined.series.values()
        self.assertEqual(series.details["breaks"], [3])
        self.assertEqual(join.segments(series), [(0, 3), (3, 5)])
        sel = api_client.battery(joined.series)[0]
        lo, hi = np.datetime64("2026-01-01T00:00"), np.datetime64("2026-01-01T04:00")
        d = figures.raw_trace_data(sel, lo, hi)
        self.assertEqual(d["y"], [1.0, 2.0, 3.0, None, 4.0, 5.0])
        self.assertEqual(d["x"][3], "2026-01-01T01:30:00")
        self.assertEqual(joined.changes[0]["time"], "2026-01-01T01:30:00")

    def test_join_rule(self):
        """not joined: other stations, other units (Pa vs hPa), other depths; a key repeated in one logger gets the sensor name"""
        a, b, c = logger("a", "S1"), logger("b", "S1"), logger("c", "S2")
        joined = join.join([
            (a, {"p": daily(["2026-01-01"], [1013], name="BarometricPressure", unit="hPa", z=2.0),
                 "g1": daily(["2026-01-01"], [1], z=-0.1), "g2": daily(["2026-01-01"], [1], z=-0.2),
                 "s1": daily(["2026-01-01"], [1], name="SensorTemp", sensor="Inc1", z=0.5),
                 "s2": daily(["2026-01-01"], [1], name="SensorTemp", sensor="Inc2", z=0.5)}),
            (b, {"p": daily(["2026-01-02"], [101300], name="BarometricPressure", unit="Pa", z=2.0),
                 "g1": daily(["2026-01-02"], [1], z=-0.1), "g3": daily(["2026-01-02"], [1], z=-0.3),
                 "s1": daily(["2026-01-02"], [1], name="SensorTemp", sensor="Inc1", z=0.5)}),
            (c, {"g1": daily(["2026-01-03"], [1], z=-0.1)}),
        ])
        loggers = {k: s.details["loggers"] for k, s in joined.series.items()}
        self.assertEqual(loggers["S1|GroundTemperature|Temperature|C|-0.1"], ["a", "b"])
        self.assertEqual(loggers["S2|GroundTemperature|Temperature|C|-0.1"], ["c"])
        self.assertEqual(loggers["S1|GroundTemperature|Temperature|C|-0.2"], ["a"])
        self.assertEqual(loggers["S1|GroundTemperature|Temperature|C|-0.3"], ["b"])
        self.assertEqual(loggers["S1|BarometricPressure|Temperature|hPa|"], ["a"])
        self.assertEqual(loggers["S1|BarometricPressure|Temperature|Pa|"], ["b"])
        self.assertEqual(loggers["S1|SensorTemp|Temperature|C||Inc1"], ["a"])
        self.assertEqual(loggers["S1|SensorTemp|Temperature|C||Inc2"], ["a"])
        self.assertEqual(loggers["S1|SensorTemp|Temperature|C|"], ["b"])
        kpa = sorted(round(float(s.series.mean[0]), 6) for s in api_client.weather(joined.series, "BarometricPressure"))
        self.assertEqual(kpa, [101.3, 101.3])
        self.assertEqual([c_["logger"] for c_ in joined.changes], ["b", "c"])

    def test_short_label(self):
        """a logger's short label is its catalogue label without the period"""
        self.assertEqual(join.short_label({"label": "CR300_M6 (12096), 2026-10-01 to 2026-10-05"}),
                         "CR300_M6 (12096)")
        self.assertEqual(join.short_label({"label": "X"}), "X")
        self.assertEqual(join.short_label({"value": "deveui:1"}), "deveui:1")

    def test_empty(self):
        """loggers without data: no series and no change; a logger without data between two others is skipped"""
        a, b, c = logger("a", "S"), logger("b", "S"), logger("c", "S")
        empty = daily([], [])
        joined = join.join([(a, {"k": daily(["2026-01-01"], [1])}), (b, {"k": empty}), (c, {})])
        self.assertEqual([s.details["loggers"] for s in joined.series.values()], [["a"]])
        self.assertEqual(joined.changes, [])
        self.assertEqual(join.join([]).series, {})
