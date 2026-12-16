"""The monitoring_db API client (apps/tsp/v1/api_client.py) against the fake API (tests/tsp/fake_api.py):
what it requests (from the fake API's request log), what it returns, and the messages it
gives when the API fails."""
import datetime as dt
import json
import time
import unittest

import support

from v1 import api_client
from v1 import texts

QAA = {"station": "QAA2017-03", "serial": "A522C4"}
NOW = dt.datetime(2026, 11, 10, 9, 30, 15, tzinfo=dt.timezone.utc)


def client(base_url, **kw):
    kw = {"timeout_s": 5.0, "max_parallel": 4, "chunk_years": 5, **kw}
    return api_client.Client(base_url, **kw)


def ts(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def metadata_fixture():
    return json.loads((support.FIXTURES / "metadata.json").read_text(encoding="utf-8"))


class ChunkTest(unittest.TestCase):

    def assert_covers(self, params, first, last):
        """The requests touch end to start with no gap or overlap, from first to last."""
        spans = sorted((ts(p["start"]), ts(p["end"])) for p in params)
        self.assertEqual(spans[0][0], first)
        self.assertEqual(spans[-1][1], last)
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertEqual(start - end, dt.timedelta(seconds=1), f"{end} -> {start}")
        for start, end in spans:
            self.assertLessEqual(start, end)

    def test_chunks_cover_period(self):
        """a load is split at 1 August into chunks that cover the period exactly, without gap or overlap"""
        server = support.api()
        c = client(support.api_url(server), chunk_years=2)
        result = c.daily(QAA, dt.date(2015, 3, 10), dt.date(2021, 9, 5), now=NOW)
        params = support.requests_to(server, "daily")
        self.assertEqual(len(params), 4)    # 2015-03-10.., 2016-08-01.., 2018-08-01.., 2020-08-01..
        self.assert_covers(params, ts("2015-03-10T00:00:00Z"), ts("2021-09-05T23:59:59Z"))
        self.assertEqual(sorted(p["start"] for p in params)[1:],
                         ["2016-08-01T00:00:00Z", "2018-08-01T00:00:00Z", "2020-08-01T00:00:00Z"])
        for p in params:
            self.assertEqual({k: p[k] for k in ("station", "serial")}, QAA)
            self.assertNotIn("calibrated", p)          # the API's defaults apply
            self.assertNotIn("include_masked", p)
        self.assertEqual([r.start for r in result.requests], sorted(r.start for r in result.requests))
        self.assertEqual(len(result.payloads), 4)
        self.assertGreater(result.bytes, 10_000)
        self.assertGreater(result.wall_seconds, 0)

    def test_chunks_end_now(self):
        """a period up to today ends at the current time; one up to a past day at its last second"""
        server = support.api()
        c = client(support.api_url(server), chunk_years=5)
        c.daily(QAA, dt.date(2017, 8, 1), NOW.date(), now=NOW)
        self.assert_covers(support.requests_to(server, "daily"),
                           ts("2017-08-01T00:00:00Z"), ts("2026-11-10T09:30:15Z"))
        self.assertEqual(len(support.requests_to(server, "daily")), 2)
        server = support.api()
        c.daily(QAA, dt.date(2021, 8, 1), dt.date(2022, 7, 31), now=NOW)
        self.assertEqual([(p["start"], p["end"]) for p in support.requests_to(server, "daily")],
                         [("2021-08-01T00:00:00Z", "2022-07-31T23:59:59Z")])

    def test_chunk_merge_matches_one_request(self):
        """a year fetched in one-year chunks gives the same days and values as in one request"""
        server = support.api()
        one = client(support.api_url(server), chunk_years=10).daily(
            QAA, dt.date(2019, 8, 1), dt.date(2024, 7, 31), now=NOW)
        many = client(support.api_url(server), chunk_years=1).daily(
            QAA, dt.date(2019, 8, 1), dt.date(2024, 7, 31), now=NOW)
        self.assertEqual((len(one.requests), len(many.requests)), (1, 5))
        days = lambda r: [d for p in r.payloads for d in p["time"]]  # noqa: E731
        self.assertEqual(days(one), days(many))       # no day twice, none missing
        self.assertEqual(len(days(one)), 366)         # 2021-08-01 .. 2022-08-01 (partial)

    def test_parallel_limit(self):
        """at most MDB_API_MAX_PARALLEL requests are in flight at once"""
        server = support.api()
        server.delay = 0.1
        c = client(support.api_url(server), chunk_years=1, max_parallel=2)
        t0 = time.perf_counter()
        result = c.daily(QAA, dt.date(2018, 8, 1), dt.date(2024, 7, 31), now=NOW)
        elapsed = time.perf_counter() - t0
        self.assertEqual(len(result.requests), 6)
        self.assertEqual(server.max_inflight, 2)
        self.assertGreaterEqual(elapsed, 0.28)         # 6 requests, 2 at a time, 0.1 s each
        self.assertGreaterEqual(result.request_seconds, 0.58)


class ErrorTest(unittest.TestCase):

    def assert_api_error(self, call, expected):
        with self.assertLogs("tsp.api", level="WARNING") as logs:
            with self.assertRaises(api_client.ApiError) as cm:
                call()
        self.assertIn(expected, str(cm.exception))
        self.assertNotIn("Traceback", str(cm.exception))
        self.assertEqual(len(logs.records), 1, logs.output)
        return str(cm.exception)

    def test_timeout(self):
        """an API that does not answer gives the timeout message after MDB_API_TIMEOUT_S"""
        sock, port = support.silent_port()
        self.addCleanup(sock.close)
        c = client(f"http://127.0.0.1:{port}/mdb", timeout_s=0.25)
        t0 = time.perf_counter()
        self.assert_api_error(lambda: c.daily(QAA, dt.date(2021, 8, 1), dt.date(2021, 9, 1), now=NOW),
                              "did not answer within 0.25 s")
        self.assertLess(time.perf_counter() - t0, 3)

    def test_refused(self):
        """an API that refuses connections gives the 'cannot be reached' message"""
        c = client(f"http://127.0.0.1:{support.closed_port()}/mdb")
        self.assert_api_error(c.metadata, texts.API_UNREACHABLE)
        self.assert_api_error(lambda: c.daily(QAA, dt.date(2010, 8, 1), dt.date(2021, 9, 1), now=NOW),
                              texts.API_UNREACHABLE)

    def test_api_error_shape(self):
        """an API error answer (JSON error shape) shows the API's message and code"""
        server = support.api()
        c = client(support.api_url(server))
        msg = self.assert_api_error(
            lambda: c.daily({**QAA, "bogus": "1"}, dt.date(2021, 8, 1), dt.date(2021, 9, 1), now=NOW),
            "Unsupported query parameters supplied.")
        self.assertIn("INVALID_QUERY", msg)
        self.assertIn("HTTP 400", msg)
        self.assert_api_error(
            lambda: c.daily({"station": "QAA2017-03", "serial": "NOPE"}, dt.date(2021, 8, 1),
                            dt.date(2021, 9, 1), now=NOW),
            "SERIAL_NOT_FOUND")

    def test_error_in_one_chunk(self):
        """an error in any chunk fails the whole load with one message"""
        server = support.api()
        server.force = (504, {"error": {"code": "QUERY_TIMEOUT", "message": "Query took too long.",
                                        "details": {}}})
        c = client(support.api_url(server), chunk_years=1)
        self.assert_api_error(lambda: c.daily(QAA, dt.date(2015, 8, 1), dt.date(2021, 9, 1), now=NOW),
                              "Query took too long. (QUERY_TIMEOUT, HTTP 504)")

    def test_invalid_answers(self):
        """an answer that is not JSON, or an error page without JSON, gives a short message"""
        server = support.api()
        c = client(support.api_url(server))
        server.force = (200, b"<html>maintenance</html>")
        self.assert_api_error(c.metadata, texts.API_INVALID)
        server.force = (200, b"[1, 2]")
        self.assert_api_error(lambda: c.daily(QAA, dt.date(2021, 8, 1), dt.date(2021, 9, 1), now=NOW),
                              texts.API_INVALID)
        server.force = (502, b"<html>Bad Gateway</html>")
        self.assert_api_error(lambda: c.daily(QAA, dt.date(2021, 8, 1), dt.date(2021, 9, 1), now=NOW),
                              "HTTP 502")


class MetadataTest(unittest.TestCase):

    def test_metadata_cached(self):
        """the metadata is requested once and cached; a failure is not cached"""
        server = support.api()
        c = client(support.api_url(server))
        server.force = (500, {"error": {"code": "INTERNAL_ERROR", "message": "boom", "details": {}}})
        with self.assertLogs("tsp.api", level="WARNING"):
            with self.assertRaises(api_client.ApiError):
                c.metadata()
        server.force = None
        first = c.metadata()
        second = c.metadata()
        self.assertIs(first, second)
        self.assertEqual(len(support.requests_to(server, "metadata")), 2)

    def test_station_list(self):
        """the borehole list holds stations with ground temperature sensors below the surface, with their loggers"""
        meta = metadata_fixture()
        # a station without GroundTemperature series (every station of the fixture, trimmed
        # from production, is a borehole): left out
        meta["stations"].append({"id": 999, "identifier": "NO-GT", "name": "No ground temperature"})
        meta["recording_devices"].append({"id": 999, "deveui": "", "display_name": "Logger", "serial": "X1",
                                          "station_id": 999, "station_identifier": "NO-GT"})
        meta["sensors"].append({"id": 999, "name": "Batt", "relative_z": 1.0, "recording_device_id": 999})
        meta["timeseries"].append({"id": 999, "sensor_id": 999, "name": "BatteryVoltage"})
        boreholes = api_client.stations(meta)
        by_id = {s["identifier"]: s for s in boreholes}
        self.assertEqual(sorted(by_id), ["GIOS-ITI", "GIOS-SIS", "ILU16013T", "KAN-OBO-B", "KAN2005-01",
                                         "NUKI-SIS-M9", "QAA2017-03"])
        # NUKI-SIS-M9: its logger without a serial by its deveui
        self.assertEqual([d["value"] for d in by_id["NUKI-SIS-M9"]["devices"]],
                         ["serial:12215", "deveui:feedbeefcafe0001"])
        # KAN2005-01: only the logger with sensors below the surface (not the Agilent one)
        self.assertEqual([d["value"] for d in by_id["KAN2005-01"]["devices"]], ["serial:34953"])
        self.assertEqual(by_id["QAA2017-03"]["devices"],
                         [{"value": "serial:A522C4", "label": "A522C4 — Geoprecision"}])
        self.assertEqual(by_id["KAN-OBO-B"]["devices"][0]["value"], "serial:NoSerial-KAN-OBO-B")
        self.assertEqual(len(by_id["ILU16013T"]["devices"]), 2)
        self.assertEqual(api_client.device_params("QAA2017-03", "serial:A522C4"), QAA)

    def test_logger_without_serial(self):
        """a logger without a serial is selected by its deveui alone; one with neither is left out"""
        meta = {
            "stations": [{"id": 1, "identifier": "S1", "name": "Mast 1"}],
            "recording_devices": [
                {"id": 10, "deveui": "feed0001", "display_name": "Tekbox", "serial": "", "station_id": 1},
                {"id": 11, "deveui": "", "display_name": "Ghost", "serial": "", "station_id": 1}],
            "sensors": [{"id": 100, "relative_z": -0.5, "recording_device_id": 10},
                        {"id": 101, "relative_z": -0.5, "recording_device_id": 11},
                        {"id": 102, "relative_z": 2.0, "recording_device_id": 10}],
            "timeseries": [{"id": 1, "sensor_id": 100, "name": "GroundTemperature"},
                           {"id": 2, "sensor_id": 101, "name": "GroundTemperature"},
                           {"id": 3, "sensor_id": 102, "name": "AirTemp"}],
        }
        [s] = api_client.stations(meta)
        self.assertEqual(s["label"], "S1 · Mast 1")
        self.assertEqual(s["devices"], [{"value": "deveui:feed0001", "label": "feed0001 — Tekbox"}])
        self.assertEqual(api_client.device_params("S1", "deveui:feed0001"), {"deveui": "feed0001"})

    def test_metadata_unexpected_shape(self):
        """metadata in an unexpected shape gives the 'cannot be read' message"""
        with self.assertLogs("tsp.api", level="WARNING"):
            with self.assertRaises(api_client.ApiError) as cm:
                api_client.stations({"stations": [{"id": 1}], "recording_devices": [{"id": 1}],
                                     "sensors": [{"relative_z": -1.0}],     # no id
                                     "timeseries": [{"sensor_id": 1, "name": "GroundTemperature"}]})
        self.assertEqual(str(cm.exception), texts.API_INVALID)


if __name__ == "__main__":
    unittest.main()
