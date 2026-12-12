"""Trumpet and time-series computation (core/trumpet.py), through its public interface only:
recorded API payloads (tests/tsp/fixtures/, see its README) and synthetic payloads in the
/api/v2/measurements/daily shape."""
import datetime
import functools
import json
import time
import unittest

import support  # noqa: F401

from core import trumpet

FIXTURES = support.FIXTURES


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=None)
def golden():
    # run_unit.py runs every test on its own (no setUpClass), so cache the parsed fixture
    return trumpet.parse_daily(fixture("qaa2017-03_a522c4_2021.json"))


def col(key, z, mean, count=None, lo=None, hi=None, ts="GroundTemperature"):
    """A synthetic column: mean per day (None = no data); count 24 where there is data."""
    if count is None:
        count = [0 if m is None else 24 for m in mean]
    return {"key": key, "relative_z": z, "timeseries_name": ts, "calibration": None,
            "mean": mean, "min": mean if lo is None else lo, "max": mean if hi is None else hi,
            "count": count}


def payload(days, cols):
    """A /daily payload: ``days`` is a list of YYYY-MM-DD or the first of consecutive days."""
    if isinstance(days, str):
        d0 = datetime.date.fromisoformat(days)
        days = [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(len(cols[0]["mean"]))]
    return {
        "time": list(days),
        "columns": [{k: c[k] for k in ("key", "relative_z", "timeseries_name", "calibration")}
                    for c in cols],
        "values": {k: [c[k] for c in cols] for k in ("mean", "min", "max", "count")},
    }


def profile(maxes, depths=None):
    """One day (2021-09-01) with the given temperature per depth: the year 2021's max curve."""
    depths = depths or [float(i + 1) for i in range(len(maxes))]
    return trumpet.parse_daily(payload(
        "2021-09-01", [col(f"S{i}", -z, [t]) for i, (z, t) in enumerate(zip(depths, maxes))]))


def alt_of(maxes, depths=None, mode="means"):
    return trumpet.trumpet(profile(maxes, depths), 2021, mode)["alt"]


def full_year(year, temps_by_depth, missing=0):
    """A sensor per depth with a value every day of hydrological year ``year``, except the
    last ``missing`` days. temps_by_depth: {depth: f(day index) -> temperature}."""
    n = (datetime.date(year + 1, 8, 1) - datetime.date(year, 8, 1)).days
    cols = [col(f"D{z}", -z, [f(i) if i < n - missing else None for i in range(n)])
            for z, f in temps_by_depth.items()]
    return payload(f"{year}-08-01", cols)


class GoldenTest(unittest.TestCase):
    """QAA2017-03, 2021-22: the pypf poster figure, uncalibrated (fixture README)."""

    def setUp(self):
        self.daily = golden()

    def test_golden_means(self):
        """golden: QAA2017-03 2021-22 in daily-means mode matches the poster (uncalibrated ALT 1.97 m)"""
        t = trumpet.trumpet(self.daily, 2021)
        self.assertEqual(t["period"], "2021-2022")
        self.assertEqual(len(t["depths"]), 20)
        self.assertEqual((t["depths"][0], t["depths"][-1]), (0.1, 20.0))
        self.assertAlmostEqual(t["max"][0], 15.7, delta=0.1)
        self.assertAlmostEqual(t["min"][0], -30.0, delta=0.1)
        self.assertAlmostEqual(t["alt"], 1.97, delta=0.01)
        self.assertAlmostEqual(t["mean"][-1], -8.25, delta=0.05)
        self.assertEqual(t["zaa"]["exact"], False)
        self.assertEqual(t["zaa"]["depth"], 20.0)
        self.assertAlmostEqual(t["zaa"]["temperature"], -8.25, delta=0.05)
        self.assertEqual(set(t["valid_days"]), {365})
        self.assertTrue(t["complete"])

    def test_golden_extremes(self):
        """golden: daily-extremes mode encloses daily-means mode at every depth, same depths and T(zaa)"""
        m = trumpet.trumpet(self.daily, 2021, "means")
        e = trumpet.trumpet(self.daily, 2021, "extremes")
        self.assertEqual(e["depths"], m["depths"])
        for i in range(len(m["depths"])):
            self.assertGreaterEqual(e["max"][i], m["max"][i])
            self.assertLessEqual(e["min"][i], m["min"][i])
            self.assertAlmostEqual(e["mean"][i], m["mean"][i], places=3)
        self.assertGreater(e["max"][0], m["max"][0] + 1)   # daily max at the surface: clearly higher
        self.assertEqual(e["zaa"], m["zaa"])
        self.assertIsNotNone(e["alt"])

    def test_golden_partial_day(self):
        """golden: the partial day 2022-08-01 belongs to year 2022, not 2021"""
        self.assertEqual(trumpet.years(self.daily), [2021, 2022])
        y22 = trumpet.trumpet(self.daily, 2022)
        self.assertEqual(set(y22["valid_days"]), {1})
        self.assertFalse(y22["complete"])
        stores = trumpet.all_trumpets(self.daily)
        self.assertEqual(stores["default_year"], 2021)

    def test_all_trumpets_json(self):
        """all_trumpets is plain JSON (no NaN) and survives a JSON round trip unchanged"""
        stores = trumpet.all_trumpets(self.daily)
        text = json.dumps(stores, allow_nan=False)
        back = json.loads(text)
        self.assertEqual(back, stores)
        self.assertEqual(back["years"], [2021, 2022])
        self.assertEqual(set(back["means"]), {"2021", "2022"})
        self.assertEqual(set(back["extremes"]), {"2021", "2022"})
        # per mode, outward to 5 °C: means -30.0 .. 15.7, extremes -31.2 .. 20.9
        self.assertEqual(back["x_range"], {"means": [-30, 20], "extremes": [-35, 25]})
        self.assertEqual(trumpet.x_range(back), [-35, 25])   # both modes
        self.assertEqual(back["depth_max"], 20.0)
        self.assertEqual(trumpet.default_year(back), 2021)
        json.dumps(trumpet.timeseries(self.daily), allow_nan=False)
        self.assertLess(len(text), 30_000)

    def test_golden_columns(self):
        """battery voltage and logger temperature columns are ignored, sensors run shallow to deep"""
        series = trumpet.timeseries(self.daily)
        self.assertEqual(len(series), 20)
        self.assertTrue(all(s["key"].endswith("__GroundTemperature") for s in series))
        depths = [s["depth"] for s in series]
        self.assertEqual(depths, sorted(depths))


class RecordedChunksTest(unittest.TestCase):
    """GIOS2023-07: an incomplete year from two recorded chunks with different columns."""

    def test_incomplete_year_from_chunks(self):
        """two recorded chunks merge into one incomplete year with per-depth coverage"""
        daily = trumpet.parse_daily([fixture("gios2023-07_a5444c_2023a.json"),
                                     fixture("gios2023-07_a5444c_2023b.json")])
        self.assertEqual(trumpet.years(daily), [2023])
        t = trumpet.trumpet(daily, 2023)
        self.assertEqual(t["days_in_year"], 366)
        self.assertEqual(len(t["depths"]), 19)
        self.assertEqual(t["depths"][-1], 40.0)
        by_depth = dict(zip(t["depths"], t["valid_days"]))
        self.assertEqual(by_depth[0.1], 135)        # 2023-09-19 .. 2024-01-31
        self.assertEqual(by_depth[40.0], 20)        # 2023-09-19 .. 2023-10-08
        self.assertAlmostEqual(dict(zip(t["depths"], t["coverage"]))[0.1], 135 / 366, places=3)
        self.assertFalse(t["complete"])
        self.assertIsNone(t["alt"])                 # max curve positive at every depth
        self.assertEqual((t["zaa"]["depth"], t["zaa"]["exact"]), (40.0, False))
        surface = trumpet.timeseries(daily)[0]
        self.assertEqual(len(surface["dates"]), 135)   # contiguous across the chunk border
        self.assertNotIn(None, surface["mean"])
        stores = trumpet.all_trumpets(daily)
        self.assertEqual(stores["default_year"], 2023)   # no complete year: the latest


class AltTest(unittest.TestCase):

    def test_alt_interpolates_first_crossing(self):
        """ALT is the linearly interpolated first zero crossing of the max curve"""
        self.assertAlmostEqual(alt_of([2.0, -2.0], [1.0, 3.0]), 2.0)
        self.assertAlmostEqual(alt_of([3.0, 1.0, -1.0, 1.0, -1.0]), 2.5)

    def test_alt_no_crossing(self):
        """ALT is n/a when the max curve is positive or negative at every depth"""
        self.assertIsNone(alt_of([5.0, 3.0, 1.0]))
        self.assertIsNone(alt_of([-1.0, -2.0, -3.0]))

    def test_alt_shallowest_not_positive(self):
        """ALT is n/a when the max at the shallowest depth is 0 or below, even with a crossing deeper"""
        self.assertIsNone(alt_of([-1.0, 2.0, -1.0]))
        self.assertIsNone(alt_of([0.0, -1.0]))

    def test_alt_exact_zero_nodes(self):
        """a node at exactly 0 °C is one crossing, at that node (pypf exclude_zeros)"""
        self.assertAlmostEqual(alt_of([1.0, 0.0, -1.0]), 2.0)
        self.assertAlmostEqual(alt_of([1.0, 0.0, 0.0, -1.0]), 2.0)   # top of the 0 °C interval
        self.assertAlmostEqual(alt_of([1.0, 0.5, 0.0]), 3.0)

    def test_alt_uses_shallowest_depth_with_data(self):
        """ALT skips a sensor without data in the year and starts at the shallowest one with data"""
        p = payload("2021-09-01", [col("A", -0.5, [None]), col("B", -1.0, [2.0]),
                                   col("C", -2.0, [-2.0])])
        t = trumpet.trumpet(trumpet.parse_daily(p), 2021)
        self.assertEqual(t["depths"], [1.0, 2.0])
        self.assertAlmostEqual(t["alt"], 1.5)

    def test_alt_per_mode(self):
        """daily-extremes ALT comes from the max of the daily max"""
        p = payload("2021-09-01", [col("A", -1.0, [-1.0], lo=[-2.0], hi=[1.0]),
                                   col("B", -2.0, [-2.0], lo=[-3.0], hi=[-1.0])])
        daily = trumpet.parse_daily(p)
        self.assertIsNone(trumpet.trumpet(daily, 2021, "means")["alt"])
        self.assertAlmostEqual(trumpet.trumpet(daily, 2021, "extremes")["alt"], 1.5)


class TrumpetTest(unittest.TestCase):

    def test_zaa_exact(self):
        """T(zaa) is the first depth with max - min <= 0.1 °C, with its mean (exact)"""
        p = full_year(2021, {
            1.0: lambda i: 5.0 * (1 if i % 2 else -1),
            10.0: lambda i: -3.0 + 0.04 * (i % 3),     # range 0.08
            15.0: lambda i: -4.0,                      # flat too, but deeper
        })
        t = trumpet.trumpet(trumpet.parse_daily(p), 2021)
        self.assertEqual(t["zaa"]["exact"], True)
        self.assertEqual(t["zaa"]["depth"], 10.0)
        self.assertAlmostEqual(t["zaa"]["temperature"], -2.96, delta=0.001)

    def test_zaa_deepest(self):
        """without a depth of zero annual amplitude T(zaa) is the mean at the deepest depth"""
        p = full_year(2021, {1.0: lambda i: float(i % 10), 5.0: lambda i: -2.0 + 0.2 * (i % 2)})
        t = trumpet.trumpet(trumpet.parse_daily(p), 2021, "extremes")
        self.assertEqual((t["zaa"]["depth"], t["zaa"]["exact"]), (5.0, False))
        self.assertAlmostEqual(t["zaa"]["temperature"], -1.9, delta=0.001)

    def test_ninety_percent_rule(self):
        """daily-means mode drops days below 90 % of the usual count; daily-extremes keeps them"""
        means = [0.0] * 10 + [9.0, 8.0]
        count = [24] * 10 + [12, 22]           # 50 % (dropped), 92 % (kept)
        p = payload("2021-09-01", [col("A", -1.0, means, count=count)])
        daily = trumpet.parse_daily(p)
        m = trumpet.trumpet(daily, 2021, "means")
        e = trumpet.trumpet(daily, 2021, "extremes")
        self.assertEqual((m["max"][0], m["valid_days"][0]), (8.0, 11))
        self.assertEqual((e["max"][0], e["valid_days"][0]), (9.0, 12))

    def test_ninety_percent_rule_threshold(self):
        """the usual count is the most frequent one: of a usual 24, 21 (87.5 %) is dropped, 22 and 30 kept"""
        count = [24] * 10 + [21, 22, 30]
        p = payload("2021-09-01", [col("A", -1.0, [0.0] * 10 + [5.0, 4.0, 3.0], count=count)])
        t = trumpet.trumpet(trumpet.parse_daily(p), 2021)
        self.assertEqual((t["max"][0], t["valid_days"][0]), (4.0, 12))

    def test_nominal_count_per_year(self):
        """the usual daily count is found per year, so a change of logging interval between years is fine"""
        p = payload("2021-07-30", [col("A", -1.0, [1.0, 2.0, 3.0, 4.0], count=[4, 4, 24, 24])])
        daily = trumpet.parse_daily(p)
        self.assertEqual(trumpet.trumpet(daily, 2020)["valid_days"], [2])
        self.assertEqual(trumpet.trumpet(daily, 2021)["valid_days"], [2])

    def test_year_boundaries(self):
        """July 31 belongs to the year that began the August before, August 1 to the next"""
        p = payload("2021-07-31", [col("A", -1.0, [5.0, 7.0])])
        daily = trumpet.parse_daily(p)
        self.assertEqual(trumpet.years(daily), [2020, 2021])
        self.assertEqual(trumpet.trumpet(daily, 2020)["max"], [5.0])
        self.assertEqual(trumpet.trumpet(daily, 2021)["max"], [7.0])
        self.assertEqual(trumpet.trumpet(daily, 2021)["period"], "2021-2022")

    def test_years_before_1970(self):
        """old records (before 1970) fall into the right hydrological years"""
        p = payload(["1967-07-31", "1967-08-01", "1968-07-31", "1968-08-01"],
                    [col("A", -1.0, [1.0, 2.0, 3.0, 4.0])])
        daily = trumpet.parse_daily(p)
        self.assertEqual(trumpet.years(daily), [1966, 1967, 1968])
        self.assertEqual(trumpet.trumpet(daily, 1967)["max"], [3.0])
        self.assertEqual(trumpet.trumpet(daily, 1967)["valid_days"], [2])

    def test_depth_missing_in_one_year(self):
        """a depth without data in a year is left out of that year only"""
        p = payload("2021-07-30", [col("A", -1.0, [1.0, 1.0, 1.0, 1.0]),
                                   col("B", -2.0, [2.0, 2.0, None, None])])
        daily = trumpet.parse_daily(p)
        self.assertEqual(trumpet.trumpet(daily, 2020)["depths"], [1.0, 2.0])
        t = trumpet.trumpet(daily, 2021)
        self.assertEqual(t["depths"], [1.0])
        self.assertEqual(len(t["max"]), 1)
        self.assertEqual(trumpet.trumpet(daily, 2019)["depths"], [])

    def test_coverage_complete_and_default_year(self):
        """coverage per depth, the 90 % complete flag and the default year (latest complete, else latest)"""
        p2020 = full_year(2020, {1.0: lambda i: 1.0, 2.0: lambda i: -1.0}, missing=36)  # 329/365
        p2021 = full_year(2021, {1.0: lambda i: 1.0, 2.0: lambda i: -1.0}, missing=37)  # 328/365
        p2022 = full_year(2022, {1.0: lambda i: 1.0}, missing=100)
        daily = trumpet.parse_daily([p2020, p2021, p2022])
        t20, t21 = trumpet.trumpet(daily, 2020), trumpet.trumpet(daily, 2021)
        self.assertEqual(t20["coverage"], [round(329 / 365, 3)] * 2)
        self.assertTrue(t20["complete"])
        self.assertFalse(t21["complete"])
        self.assertEqual(trumpet.all_trumpets(daily)["default_year"], 2020)
        only_incomplete = trumpet.parse_daily([p2021, p2022])
        self.assertEqual(trumpet.all_trumpets(only_incomplete)["default_year"], 2022)

    def test_unknown_mode(self):
        """an unknown mode is an error"""
        with self.assertRaises(ValueError):
            trumpet.trumpet(profile([1.0]), 2021, "median")


class ParseTest(unittest.TestCase):

    def test_merge_overlapping_day(self):
        """a day split over two chunks merges: counts added, mean weighted by count, min and max"""
        a = payload("2022-07-31", [col("A", -1.0, [5.0, 1.0], count=[24, 4], lo=[4.0, 0.0], hi=[6.0, 2.0])])
        b = payload("2022-08-01", [col("A", -1.0, [3.0, 3.0], count=[20, 24], lo=[-1.0, 2.0], hi=[4.0, 4.0])])
        for chunks in ([a, b], [b, a]):
            daily = trumpet.parse_daily(chunks)
            s = trumpet.timeseries(daily)[0]
            self.assertEqual(s["dates"], ["2022-07-31", "2022-08-01", "2022-08-02"])
            self.assertEqual(s["mean"], [5.0, round((4 * 1.0 + 20 * 3.0) / 24, 3), 3.0])
            self.assertEqual(s["min"], [4.0, -1.0, 2.0])
            self.assertEqual(s["max"], [6.0, 4.0, 4.0])
            self.assertEqual(trumpet.trumpet(daily, 2022)["valid_days"], [2])   # 24 of 24 now

    def test_columns_differ_between_chunks(self):
        """a sensor present in only one chunk is kept"""
        a = payload("2021-09-01", [col("A", -1.0, [1.0])])
        b = payload("2021-09-02", [col("A", -1.0, [2.0]), col("B", -3.0, [-1.0])])
        daily = trumpet.parse_daily([a, b])
        self.assertEqual([s["depth"] for s in trumpet.timeseries(daily)], [1.0, 3.0])
        self.assertEqual(trumpet.trumpet(daily, 2021)["valid_days"], [2, 1])

    def test_ignored_columns(self):
        """only GroundTemperature columns at or below the surface are used (depth = -relative_z)"""
        p = payload("2021-09-01", [
            col("air", 2.0, [10.0], ts="AirTemperature"),
            col("above", 0.5, [9.0]),
            col("batt", -1.0, [12.0], ts="BatteryVoltage"),
            col("nodepth", None, [8.0]),
            col("surface", 0.0, [1.0]),
            col("deep", -2.0, [-1.0]),
        ])
        daily = trumpet.parse_daily(p)
        series = trumpet.timeseries(daily)
        self.assertEqual([(s["key"], s["depth"]) for s in series], [("surface", 0.0), ("deep", 2.0)])
        self.assertEqual(trumpet.trumpet(daily, 2021)["max"], [1.0, -1.0])

    def test_duplicate_depth(self):
        """of two columns at the same depth the first in API order is used"""
        p = payload("2021-09-01", [col("first", -1.0, [1.0]), col("second", -1.0, [2.0]),
                                   col("shallow", -0.5, [3.0])])
        series = trumpet.timeseries(trumpet.parse_daily(p))
        self.assertEqual([s["key"] for s in series], ["shallow", "first"])
        self.assertEqual(series[1]["mean"], [1.0])

    def test_no_data(self):
        """payloads without ground temperature data give no years, no trumpets and no axis"""
        empty = {"time": [], "columns": [], "values": {"mean": [], "min": [], "max": [], "count": []}}
        only_battery = payload("2021-09-01", [col("batt", 0.5, [12.0], ts="BatteryVoltage")])
        for p in (empty, [empty, only_battery], []):
            daily = trumpet.parse_daily(p)
            self.assertEqual(trumpet.years(daily), [])
            self.assertEqual(trumpet.timeseries(daily), [])
            stores = trumpet.all_trumpets(daily)
            self.assertEqual((stores["years"], stores["x_range"], stores["depth_max"], stores["default_year"]),
                             ([], {"means": None, "extremes": None}, None, None))
            json.dumps(stores, allow_nan=False)


class TimeseriesTest(unittest.TestCase):

    def test_gap_breaks(self):
        """time series lines break (None point) only where data days are more than 7 days apart"""
        p = payload("2021-09-01", [col("A", -1.0, [1.0] + [None] * 6 + [2.0] + [None] * 7 + [3.0])])
        s = trumpet.timeseries(trumpet.parse_daily(p))[0]
        # 09-01 -> 09-08: 7 days apart, joined; 09-08 -> 09-16: 8 days apart, broken
        self.assertEqual(s["dates"], ["2021-09-01", "2021-09-08", "2021-09-09", "2021-09-16"])
        self.assertEqual(s["mean"], [1.0, 2.0, None, 3.0])
        self.assertEqual(s["min"], [1.0, 2.0, None, 3.0])
        s3 = trumpet.timeseries(trumpet.parse_daily(p), max_gap_days=3)[0]
        self.assertEqual(s3["mean"], [1.0, None, 2.0, None, 3.0])

    def test_series_values(self):
        """time series carry the daily mean, min and max of the days with data, rounded to 3 decimals"""
        p = payload("2021-09-01", [col("A", -1.0, [1.23456, None, -2.0], lo=[0.5, None, -3.0],
                                       hi=[2.0, None, -1.0])])
        s = trumpet.timeseries(trumpet.parse_daily(p))[0]
        self.assertEqual(s, {"key": "A", "depth": 1.0, "dates": ["2021-09-01", "2021-09-03"],
                             "mean": [1.235, -2.0], "min": [0.5, -3.0], "max": [2.0, -1.0]})


class AxisTest(unittest.TestCase):

    def test_x_range_rounding(self):
        """the trumpet x range covers all years of each mode, rounded outward to 5 °C"""
        p = payload("2021-09-01", [col("A", -1.0, [7.1, -2.0], lo=[6.0, -12.3], hi=[8.0, -1.0]),
                                   col("B", -2.0, [-10.0, -10.0])])
        stores = trumpet.all_trumpets(trumpet.parse_daily(p))
        self.assertEqual(stores["x_range"], {"means": [-10, 10], "extremes": [-15, 10]})
        self.assertEqual(trumpet.x_range(stores), [-15, 10])
        self.assertEqual(stores["depth_max"], 2.0)
        exact = trumpet.all_trumpets(trumpet.parse_daily(
            payload("2021-09-01", [col("A", -1.0, [-10.0, 5.0])])))
        self.assertEqual(exact["x_range"]["means"], [-10, 5])


class PerformanceTest(unittest.TestCase):

    def test_full_record_speed(self):
        """a full record (1960-2026, 20 sensors) parses and gives all trumpets in under 1 s"""
        n = (datetime.date(2026, 11, 10) - datetime.date(1960, 8, 1)).days
        cols = [col(f"S{k}", -0.5 * (k + 1), [round(-5.0 + 0.001 * ((i * (k + 7)) % 997), 3) for i in range(n)])
                for k in range(20)]
        p = payload("1960-08-01", cols)
        # best of up to 3 runs: the release build runs the apps' unit containers side by side,
        # so one run can be slowed by the others; the limit is about the code, not the load
        elapsed = float("inf")
        for _ in range(3):
            t0 = time.perf_counter()
            daily = trumpet.parse_daily(p)
            stores = trumpet.all_trumpets(daily)
            elapsed = min(elapsed, time.perf_counter() - t0)
            self.assertEqual(len(stores["years"]), 67)
            if elapsed < 1.0:
                break
        self.assertLess(elapsed, 1.0, f"best of 3: {elapsed:.2f} s")


if __name__ == "__main__":
    unittest.main()
