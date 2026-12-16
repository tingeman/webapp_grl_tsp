"""Raw series parsing and thinning (apps/tsp/v1/rawseries.py), through its public interface only:
recorded raw API payloads (tests/tsp/fixtures/, see its README) and synthetic payloads in the
/api/v2/measurements/raw shape."""
import datetime
import json
import time
import unittest

import numpy as np

import support  # noqa: F401

from v1 import rawseries
from core import trumpet

FIXTURES = support.TESTS_DIR / "fixtures"
T0 = datetime.datetime(2021, 1, 1)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def col(key, z, ts="GroundTemperature"):
    return {"key": key, "relative_z": z, "timeseries_name": ts, "calibration": None}


def payload(offsets_h, cols, values):
    """A /raw payload: times at T0 + each offset in hours; ``values`` one list per column."""
    times = [iso(T0 + datetime.timedelta(hours=h)) for h in offsets_h]
    return {"time": times, "columns": cols, "values": values}


def hourly(n, fn=None):
    """(offsets, values) of n hourly samples; values fn(i) (default i * 0.001)."""
    fn = fn or (lambda i: i * 0.001)
    return list(range(n)), [fn(i) for i in range(n)]


def one_sensor(offsets, values):
    return rawseries.parse_raw(payload(offsets, [col("S", -1.0)], [values]))


def hours(a, b):
    """(start, end) datetimes, hours a and b after T0."""
    return T0 + datetime.timedelta(hours=a), T0 + datetime.timedelta(hours=b)


def at(h):
    """ISO string of hour h after T0, as thin() prints dates."""
    return (T0 + datetime.timedelta(hours=h)).isoformat(timespec="seconds")


class ParseTest(unittest.TestCase):

    def test_columns_match_daily_selection(self):
        """the same device gives the same sensor keys and depths in raw and in daily"""
        raw = rawseries.parse_raw(fixture("qaa2017-03_a522c4_raw_2021-08.json"))
        daily = trumpet.parse_daily(fixture("qaa2017-03_a522c4_2021.json"))
        self.assertEqual(raw.keys, daily.keys)
        self.assertEqual(list(raw.depths), list(daily.depths))
        self.assertEqual(len(raw.keys), 20)
        self.assertEqual(raw.values.shape, (20, 744))
        self.assertEqual(str(raw.times[0]), "2021-08-01T00:00:00.000")

    def test_old_record_columns_match_daily_selection(self):
        """the 1968 record (snow columns above ground) selects the same sensors as daily"""
        raw = rawseries.parse_raw(fixture("kan-obo-b_raw_1968.json"))
        daily = trumpet.parse_daily(fixture("kan-obo-b_1968.json"))
        self.assertEqual(raw.keys, daily.keys)
        self.assertEqual(list(raw.depths), list(daily.depths))
        self.assertEqual(len(raw.times), 61)

    def test_non_ground_and_above_ground_columns_ignored(self):
        """columns other than ground temperature at relative_z <= 0 are not sensors"""
        p = payload([0, 1], [col("air", 0.5), col("batt", -1.0, ts="BatteryVoltage"),
                             col("g2", -2.0), col("g1", -1.0)],
                    [[1, 1], [2, 2], [3, 3], [4, 4]])
        raw = rawseries.parse_raw(p)
        self.assertEqual(raw.keys, ("g1", "g2"))
        self.assertEqual(raw.values.tolist(), [[4, 4], [3, 3]])

    def test_first_column_per_depth_wins(self):
        """two columns at one depth: the first in API order is the sensor"""
        p = payload([0], [col("first", -1.0), col("second", -1.0)], [[1.0], [2.0]])
        raw = rawseries.parse_raw(p)
        self.assertEqual(raw.keys, ("first",))
        self.assertEqual(raw.values.tolist(), [[1.0]])

    def test_nulls_become_nan(self):
        """null values are NaN"""
        raw = one_sensor([0, 1, 2], [1.0, None, 3.0])
        self.assertTrue(np.isnan(raw.values[0, 1]))
        self.assertEqual(raw.values[0, [0, 2]].tolist(), [1.0, 3.0])

    def test_chunks_concatenated_in_order_with_differing_columns(self):
        """chunks are concatenated in order; a column missing in a chunk is NaN there"""
        a = payload([0, 1], [col("s1", -1.0), col("s2", -2.0)], [[1, 2], [10, 20]])
        b = payload([2, 3], [col("s1", -1.0)], [[3, 4]])
        raw = rawseries.parse_raw([a, b])
        self.assertEqual(raw.keys, ("s1", "s2"))
        self.assertEqual(len(raw.times), 4)
        self.assertEqual(raw.values[0].tolist(), [1, 2, 3, 4])
        self.assertEqual(raw.values[1, :2].tolist(), [10, 20])
        self.assertTrue(np.isnan(raw.values[1, 2:]).all())
        self.assertTrue((np.diff(raw.times) > np.timedelta64(0, "ms")).all())

    def test_empty_payload(self):
        """a payload without rows gives an empty series per sensor"""
        raw = rawseries.parse_raw({"time": [], "columns": [col("S", -1.0)], "values": [[]]})
        self.assertEqual(raw.values.shape, (1, 0))
        out = rawseries.thin(raw, *hours(0, 10))
        self.assertEqual(out.series[0]["dates"], [])


class UnthinnedTest(unittest.TestCase):

    def test_few_points_returned_unchanged(self):
        """a window with at most max_points measurements gives every measurement, not thinned"""
        offsets, vals = hourly(100)
        out = rawseries.thin(one_sensor(offsets, vals), *hours(0, 99), max_points=100)
        s = out.series[0]
        self.assertFalse(s["thinned"])
        self.assertIsNone(out.bin_seconds)
        self.assertEqual(len(s["dates"]), 100)
        self.assertEqual(s["mean"], [round(v, 3) for v in vals])
        self.assertEqual(s["dates"][:2], ["2021-01-01T00:00:00", "2021-01-01T01:00:00"])
        self.assertEqual(s["min"], [None] * 100)
        self.assertEqual(s["max"], [None] * 100)
        self.assertEqual((s["key"], s["depth"]), ("S", 1.0))

    def test_window_selects_measurements(self):
        """only measurements within [start, end] (inclusive) are returned"""
        offsets, vals = hourly(100)
        s = rawseries.thin(one_sensor(offsets, vals), *hours(10, 20)).series[0]
        self.assertEqual(len(s["mean"]), 11)
        self.assertEqual(s["mean"][0], 0.01)

    def test_long_null_run_breaks_but_single_null_does_not(self):
        """one missing hourly value is bridged, a hole of 21 hours is one None break"""
        offsets, vals = hourly(100)
        vals[10] = None
        for i in range(40, 60):
            vals[i] = None
        s = rawseries.thin(one_sensor(offsets, vals), *hours(0, 99)).series[0]
        self.assertEqual(s["mean"].count(None), 1)
        self.assertEqual(len(s["mean"]), 100 - 21 + 1)
        i = s["mean"].index(None)
        self.assertEqual(s["mean"][i - 1], 0.039)
        self.assertEqual(s["mean"][i + 1], 0.06)
        self.assertTrue(s["dates"][i - 1] < s["dates"][i] < s["dates"][i + 1])

    def test_short_gap_in_regular_data_does_not_break(self):
        """a gap of a few hours in hourly data (below 10 x the interval) is not broken"""
        offsets = [h for h in range(100) if not 50 <= h < 55]
        s = rawseries.thin(one_sensor(offsets, [0.0] * len(offsets)), *hours(0, 99)).series[0]
        self.assertNotIn(None, s["mean"])
        self.assertEqual(len(s["mean"]), 95)

    def test_gap_below_one_hour_never_breaks(self):
        """with 1-minute data, a 30 minute gap (30 x the interval) is under 1 h: no break"""
        mins = [m for m in range(300) if not 100 <= m < 130]
        t = [iso(T0 + datetime.timedelta(minutes=m)) for m in mins]
        raw = rawseries.parse_raw({"time": t, "columns": [col("S", -1.0)], "values": [[1.0] * len(t)]})
        s = rawseries.thin(raw, *hours(0, 6)).series[0]
        self.assertNotIn(None, s["mean"])

    def test_gap_threshold_follows_median_interval(self):
        """daily data: a hole of 12 days breaks, a hole of 5 days does not"""
        days = [d for d in range(60) if not 20 <= d < 32 and not 45 <= d < 50]
        t = [iso(T0 + datetime.timedelta(days=d)) for d in days]
        raw = rawseries.parse_raw({"time": t, "columns": [col("S", -1.0)], "values": [[1.0] * len(t)]})
        s = rawseries.thin(raw, T0, T0 + datetime.timedelta(days=60)).series[0]
        self.assertEqual(s["mean"].count(None), 1)

    def test_all_null_sensor(self):
        """a sensor with only nulls gives an empty series, other sensors are unaffected"""
        p = payload(list(range(10)), [col("a", -1.0), col("b", -2.0)],
                    [[None] * 10, [float(i) for i in range(10)]])
        a, b = rawseries.thin(rawseries.parse_raw(p), *hours(0, 9)).series
        self.assertEqual((a["dates"], a["mean"], a["thinned"]), ([], [], False))
        self.assertEqual(len(b["mean"]), 10)

    def test_all_null_sensor_when_others_are_thinned(self):
        """an all-null sensor is handled while a dense one is thinned"""
        n = 5000
        p = payload(list(range(n)), [col("a", -1.0), col("b", -2.0)],
                    [[None] * n, [float(i % 7) for i in range(n)]])
        a, b = rawseries.thin(rawseries.parse_raw(p), *hours(0, n - 1)).series
        self.assertEqual(a["dates"], [])
        self.assertTrue(b["thinned"])

    def test_rounded_to_three_decimals(self):
        """values are rounded to 3 decimals as in daily"""
        s = rawseries.thin(one_sensor([0, 1], [1.23456, -0.0004]), *hours(0, 1)).series[0]
        self.assertEqual(s["mean"], [1.235, -0.0])

    def test_window_without_data_gives_empty_series(self):
        """a window outside the data gives an empty series per sensor"""
        s = rawseries.thin(one_sensor([0, 1], [1.0, 2.0]), *hours(100, 200)).series[0]
        self.assertEqual(s["dates"], [])

    def test_fixture_window_unchanged(self):
        """a month of recorded hourly data fits max_points and is returned as recorded"""
        p = fixture("qaa2017-03_a522c4_raw_2021-08.json")
        out = rawseries.thin(rawseries.parse_raw(p), "2021-08-01T00:00:00Z", "2021-08-31T23:59:59Z")
        self.assertEqual(len(out.series), 20)
        self.assertFalse(any(s["thinned"] for s in out.series))
        first = out.series[0]
        self.assertEqual(first["dates"][:2], ["2021-08-01T00:00:00", "2021-08-01T01:00:00"])
        self.assertEqual(first["mean"][0], p["values"][0][0])


class ThinnedTest(unittest.TestCase):

    def test_dense_window_is_thinned_to_max_points(self):
        """a dense window gives at most max_points points, flagged thinned, with a bin width"""
        n = 20000
        offsets, vals = hourly(n, lambda i: (i % 97) * 0.1)
        out = rawseries.thin(one_sensor(offsets, vals), *hours(0, n - 1), max_points=2000)
        s = out.series[0]
        self.assertTrue(s["thinned"])
        self.assertLessEqual(len(s["dates"]), 2000)
        self.assertGreater(len(s["dates"]), 1000)
        self.assertAlmostEqual(out.bin_seconds, (n - 1) * 3600 / 1000)
        self.assertEqual(s["dates"], sorted(s["dates"]))
        self.assertEqual(len(s["mean"]), len(s["dates"]))

    def test_thinned_points_are_measurements(self):
        """every kept point is an actual measurement at its own timestamp"""
        n = 10000
        offsets, vals = hourly(n, lambda i: ((i * 37) % 1009) * 0.01)
        s = rawseries.thin(one_sensor(offsets, vals), *hours(0, n - 1)).series[0]
        by_time = {at(i): round(v, 3) for i, v in zip(offsets, vals)}
        self.assertTrue(s["thinned"])
        for d, m in zip(s["dates"], s["mean"]):
            self.assertEqual(by_time[d], m)

    def test_single_sample_spike_survives(self):
        """a one-sample spike (up and down) inside a dense bin is kept at its own timestamp"""
        n = 20000
        offsets, vals = hourly(n, lambda i: 1.0)
        vals[7777] = 25.0
        vals[15555] = -30.0
        s = rawseries.thin(one_sensor(offsets, vals), *hours(0, n - 1)).series[0]
        self.assertTrue(s["thinned"])
        self.assertEqual(s["mean"][s["dates"].index(at(7777))], 25.0)
        self.assertEqual(s["mean"][s["dates"].index(at(15555))], -30.0)

    def test_empty_bins_break_the_line(self):
        """a hole covering whole bins gives one None point inside it, and nothing else does"""
        n = 20000
        offsets = [h for h in range(n) if not 8000 <= h < 12000]
        vals = [float(h % 13) for h in offsets]
        s = rawseries.thin(one_sensor(offsets, vals), *hours(0, n - 1)).series[0]
        self.assertTrue(s["thinned"])
        self.assertEqual(s["mean"].count(None), 1)
        i = s["mean"].index(None)
        self.assertLess(s["dates"][i - 1], at(8000))
        self.assertLess(s["dates"][i - 1], s["dates"][i])
        self.assertLess(s["dates"][i], s["dates"][i + 1])
        self.assertGreaterEqual(s["dates"][i + 1], at(12000))

    def test_thinned_series_without_holes_has_no_breaks(self):
        """regular dense data gives no None points"""
        n = 20000
        offsets, vals = hourly(n, lambda i: float(i % 5))
        s = rawseries.thin(one_sensor(offsets, vals), *hours(0, n - 1)).series[0]
        self.assertNotIn(None, s["mean"])

    def test_sensors_are_thinned_independently(self):
        """a sparse sensor stays at full resolution while a dense one is thinned"""
        t = [iso(T0 + datetime.timedelta(hours=h)) for h in range(5000)]
        sparse = [float(i) if i % 100 == 0 else None for i in range(5000)]
        dense = [float(i % 11) for i in range(5000)]
        raw = rawseries.parse_raw({"time": t, "columns": [col("sp", -1.0), col("de", -2.0)],
                                   "values": [sparse, dense]})
        sp, de = rawseries.thin(raw, *hours(0, 4999), max_points=1000).series
        self.assertFalse(sp["thinned"])
        self.assertEqual(len(sp["mean"]), 50)
        self.assertTrue(de["thinned"])

    def test_window_clips_before_thinning(self):
        """zooming into a window of a dense series gives its measurements unthinned"""
        offsets, vals = hourly(20000)
        out = rawseries.thin(one_sensor(offsets, vals), *hours(5000, 5500))
        self.assertFalse(out.series[0]["thinned"])
        self.assertEqual(len(out.series[0]["mean"]), 501)

    def test_start_end_accept_strings_and_aware_datetimes(self):
        """start and end may be ISO strings (with Z) or aware datetimes"""
        raw = one_sensor(*hourly(24))
        a = rawseries.thin(raw, "2021-01-01T05:00:00Z", "2021-01-01T10:00:00Z").series[0]
        utc = datetime.timezone.utc
        b = rawseries.thin(raw, datetime.datetime(2021, 1, 1, 5, tzinfo=utc),
                           datetime.datetime(2021, 1, 1, 10, tzinfo=utc)).series[0]
        self.assertEqual(a, b)
        self.assertEqual(len(a["mean"]), 6)


class PerformanceTest(unittest.TestCase):

    def test_ten_years_hourly_twenty_sensors_speed(self):
        """parsing and thinning 10 years of hourly data for 20 sensors takes under 1 s"""
        n = 10 * 365 * 24
        rng = np.random.default_rng(1)
        t = np.datetime64("2010-01-01T00:00:00") + np.arange(n) * np.timedelta64(1, "h")
        times = [s + "Z" for s in np.datetime_as_string(t, unit="s").tolist()]
        cols = [col(f"S{k}", -0.5 * (k + 1)) for k in range(20)]
        values = [np.round(rng.normal(-5, 3, n), 3).tolist() for _ in range(20)]
        p = {"time": times, "columns": cols, "values": values}
        # best of up to 3 runs: the release build runs the apps' unit containers side by side,
        # so one run can be slowed by the others; the limit is about the code, not the load
        elapsed = float("inf")
        for _ in range(3):
            t0 = time.perf_counter()
            raw = rawseries.parse_raw(p)
            out = rawseries.thin(raw, "2010-01-01T00:00:00Z", "2019-12-30T00:00:00Z")
            elapsed = min(elapsed, time.perf_counter() - t0)
            self.assertEqual(len(out.series), 20)
            self.assertTrue(all(s["thinned"] and len(s["dates"]) <= 2000 for s in out.series))
            if elapsed < 1.0:
                break
        self.assertLess(elapsed, 1.0, f"best of 3: {elapsed:.2f} s")


if __name__ == "__main__":
    unittest.main()
