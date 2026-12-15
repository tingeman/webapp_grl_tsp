"""Thinning of raw series (core/mdb/rawseries.py ``thin_series``; moved with the module from
tests/nuki/unit/test_v2_api_client.py in PLAN_tsp-tabs T1): pure numpy, no API."""
import unittest

import numpy as np

import support  # noqa: F401

from core.mdb import rawseries


class ThinTest(unittest.TestCase):
    def test_bucket_min_max(self):
        """thin_series keeps the min and the max of every bucket at their own times (a one-sample spike survives)"""
        n = 10_000
        t = np.datetime64("2026-01-01T00:00", "ms") + np.arange(n) * np.timedelta64(60_000, "ms")
        v = np.sin(np.arange(n) / 50.0)
        v[4321] = 9.0
        start, end = t[0], t[-1]
        kt, kv, thinned, bin_s = rawseries.thin_series(t, v, start, end, max_points=200)
        self.assertTrue(thinned)
        self.assertLessEqual(len(kt), 200)
        self.assertIn(9.0, kv.tolist())
        width = (end - start) / np.timedelta64(1, "ms") / 100
        self.assertAlmostEqual(bin_s, width / 1000)
        bins = np.minimum(((t - start) / np.timedelta64(1, "ms") / width).astype(int), 99)
        kept = set(zip(kt.tolist(), kv.tolist()))
        for b in range(100):
            sel = bins == b
            i_min, i_max = np.argmin(v[sel]), np.argmax(v[sel])
            self.assertIn((t[sel][i_min].tolist(), v[sel][i_min]), kept)
            self.assertIn((t[sel][i_max].tolist(), v[sel][i_max]), kept)
        self.assertTrue((np.diff(kt) >= np.timedelta64(0, "ms")).all())

    def test_sparse_unchanged(self):
        """thin_series returns few points unchanged, with a NaN break at a long gap and NaN values dropped"""
        t = np.array(["2026-01-01T00:00", "2026-01-01T01:00", "2026-01-01T02:00", "2026-01-02T02:00",
                      "2026-01-02T03:00"], dtype="datetime64[ms]")
        v = np.array([1.0, np.nan, 3.0, 4.0, 5.0])
        kt, kv, thinned, bin_s = rawseries.thin_series(t, v, t[0], t[-1])
        self.assertEqual((thinned, bin_s), (False, None))
        self.assertEqual(len(kt), 5)            # 4 points and one break
        self.assertTrue(np.isnan(kv[2]))
        self.assertEqual(kv[[0, 1, 3, 4]].tolist(), [1.0, 3.0, 4.0, 5.0])

    def test_thin_window(self):
        """thin_series keeps only the window start..end (inclusive)"""
        t = np.array(["2026-01-01T00:00", "2026-01-01T01:00", "2026-01-01T02:00"], dtype="datetime64[ms]")
        kt, kv, _thinned, _b = rawseries.thin_series(t, [1.0, 2.0, 3.0], "2026-01-01T01:00Z", "2026-01-01T02:00:00")
        self.assertEqual(kv.tolist(), [2.0, 3.0])
