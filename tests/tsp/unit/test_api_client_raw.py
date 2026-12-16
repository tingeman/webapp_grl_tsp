"""Client.raw of the monitoring_db API client (apps/tsp/v1/api_client.py) against the fake API
(tests/tsp/fake_api.py): the requests it makes (chunks, datetimes, parameters), what it returns and
the messages it gives when the API fails or answers in an unexpected shape."""
import datetime as dt
import time
import unittest

import support

from v1 import api_client
from v1 import texts

QAA = {"station": "QAA2017-03", "serial": "A522C4"}
NOW = dt.datetime(2026, 11, 10, 9, 30, 15, tzinfo=dt.timezone.utc)
RAW_URL = "/api/v2/measurements/raw"


def client(base_url, **kw):
    kw = {"timeout_s": 5.0, "max_parallel": 4, "chunk_years": 5, "raw_chunk_years": 1, **kw}
    return api_client.Client(base_url, **kw)


def ts(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def day(y, m, d):
    return dt.date(y, m, d)


class RawRequestTest(unittest.TestCase):

    def test_chunks_cover_period(self):
        """raw requests cover the period without gap or overlap, in chunks of raw_chunk_years"""
        server = support.api()
        c = client(support.api_url(server), raw_chunk_years=1)
        result = c.raw(QAA, day(2019, 3, 10), day(2021, 9, 5), now=NOW)
        params = support.requests_to(server, "raw")
        self.assertEqual(len(params), 4)    # 2019-03-10.., 2019-08-01.., 2020-08-01.., 2021-08-01..
        spans = sorted((ts(p["start"]), ts(p["end"])) for p in params)
        self.assertEqual(spans[0][0], ts("2019-03-10T00:00:00Z"))
        self.assertEqual(spans[-1][1], ts("2021-09-05T23:59:59Z"))
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertEqual(start - end, dt.timedelta(seconds=1))
        self.assertEqual(sorted(p["start"] for p in params)[1:],
                         ["2019-08-01T00:00:00Z", "2020-08-01T00:00:00Z", "2021-08-01T00:00:00Z"])
        self.assertEqual(support.requests_to(server, "daily"), [])
        self.assertIsInstance(result, api_client.RawResult)
        self.assertEqual(len(result.payloads), 4)
        self.assertEqual(len(result.requests), 4)
        self.assertGreater(result.bytes, 10_000)
        self.assertGreater(result.wall_seconds, 0)

    def test_chunk_length_is_raw_chunk_years(self):
        """raw_chunk_years sets the raw chunk length and chunk_years only the daily one"""
        server = support.api()
        c = client(support.api_url(server), chunk_years=1, raw_chunk_years=3)
        c.raw(QAA, day(2015, 8, 1), day(2021, 7, 31), now=NOW)
        self.assertEqual(sorted(p["start"] for p in support.requests_to(server, "raw")),
                         ["2015-08-01T00:00:00Z", "2018-08-01T00:00:00Z"])
        server = support.api()
        c.daily(QAA, day(2015, 8, 1), day(2021, 7, 31), now=NOW)
        self.assertEqual(len(support.requests_to(server, "daily")), 6)

    def test_subday_window(self):
        """a window of hours is one request with the exact datetimes; naive datetimes count as UTC"""
        server = support.api()
        c = client(support.api_url(server))
        result = c.raw(QAA, dt.datetime(2021, 8, 10, 6, 15, 20), dt.datetime(2021, 8, 10, 8, 45, 0), now=NOW)
        self.assertEqual([(p["start"], p["end"]) for p in support.requests_to(server, "raw")],
                         [("2021-08-10T06:15:20Z", "2021-08-10T08:45:00Z")])
        self.assertEqual(result.payloads[0]["time"], ["2021-08-10T07:00:00Z", "2021-08-10T08:00:00Z"])
        # an aware datetime in another zone is converted to UTC
        server = support.api()
        cet = dt.timezone(dt.timedelta(hours=1))
        c.raw(QAA, dt.datetime(2021, 8, 10, 8, 0, tzinfo=cet), dt.datetime(2021, 8, 10, 9, 30, tzinfo=cet),
              now=NOW)
        self.assertEqual([(p["start"], p["end"]) for p in support.requests_to(server, "raw")],
                         [("2021-08-10T07:00:00Z", "2021-08-10T08:30:00Z")])

    def test_window_in_the_future(self):
        """a window that lies after now gives no request and no payloads"""
        server = support.api()
        result = client(support.api_url(server)).raw(
            QAA, dt.datetime(2026, 12, 1), dt.datetime(2026, 12, 2), now=NOW)
        self.assertEqual((result.payloads, result.requests, support.requests_to(server, "raw")),
                         ([], [], []))

    def test_params_forwarded(self):
        """the logger parameters are sent as given; no calibrated or include_masked is sent"""
        server = support.api()
        client(support.api_url(server)).raw(QAA, day(2021, 8, 1), day(2021, 8, 2), now=NOW)
        [p] = support.requests_to(server, "raw")
        self.assertEqual(p, {**QAA, "start": "2021-08-01T00:00:00Z", "end": "2021-08-02T23:59:59Z"})

    def test_payloads_in_time_order(self):
        """payloads and timings come back in time order, with values aligned with time"""
        server = support.api()
        server.delay = 0.05
        c = client(support.api_url(server), raw_chunk_years=1, max_parallel=4)
        result = c.raw(QAA, dt.datetime(2019, 7, 31, 20), dt.datetime(2021, 8, 1, 5), now=NOW)
        self.assertEqual(len(result.requests), 4)
        starts = [r.start for r in result.requests]
        self.assertEqual(starts, sorted(starts))
        times = [t for p in result.payloads for t in p["time"]]
        self.assertEqual(len(times), 6)             # 2021-08-01 00:00 .. 05:00, hourly
        self.assertEqual(times, sorted(times))
        last = result.payloads[-1]
        self.assertEqual(len(last["values"]), len(last["columns"]))
        self.assertTrue(all(len(v) == len(last["time"]) for v in last["values"]))
        self.assertEqual(last["meta"]["resolution"], "raw")

    def test_chunked_equals_single(self):
        """a period fetched in chunks gives the same timestamps as in one request"""
        server = support.api()
        one = client(support.api_url(server), raw_chunk_years=3).raw(
            QAA, day(2021, 7, 1), day(2021, 9, 30), now=NOW)
        many = client(support.api_url(server), raw_chunk_years=1).raw(
            QAA, day(2021, 7, 1), day(2021, 9, 30), now=NOW)
        self.assertEqual((len(one.requests), len(many.requests)), (1, 2))
        times = lambda r: [t for p in r.payloads for t in p["time"]]  # noqa: E731
        self.assertEqual(times(one), times(many))
        self.assertEqual(len(times(one)), 744)

    def test_from_settings(self):
        """the client takes raw_chunk_years from MDB_API_RAW_CHUNK_YEARS (default 1)"""
        s = support.settings("http://x/mdb", MDB_API_RAW_CHUNK_YEARS=2)
        self.assertEqual(api_client.Client.from_settings(s).raw_chunk_years, 2)
        self.assertEqual(api_client.Client.from_settings(support.settings("http://x/mdb")).raw_chunk_years, 1)


class RawErrorTest(unittest.TestCase):

    def assert_api_error(self, call, expected):
        with self.assertLogs("tsp.api", level="WARNING") as logs:
            with self.assertRaises(api_client.ApiError) as cm:
                call()
        self.assertIn(expected, str(cm.exception))
        self.assertEqual(len(logs.records), 1, logs.output)
        self.assertIn("API raw failed", logs.output[0])
        return str(cm.exception)

    def raw_call(self, c):
        return lambda: c.raw(QAA, day(2021, 8, 1), day(2021, 9, 1), now=NOW)

    def test_timeout(self):
        """an API that does not answer gives the timeout message after MDB_API_TIMEOUT_S"""
        sock, port = support.silent_port()
        self.addCleanup(sock.close)
        c = client(f"http://127.0.0.1:{port}/mdb", timeout_s=0.25)
        t0 = time.perf_counter()
        self.assert_api_error(self.raw_call(c), "did not answer within 0.25 s")
        self.assertLess(time.perf_counter() - t0, 3)

    def test_refused(self):
        """an API that refuses connections gives the 'cannot be reached' message"""
        c = client(f"http://127.0.0.1:{support.closed_port()}/mdb")
        self.assert_api_error(self.raw_call(c), texts.API_UNREACHABLE)

    def test_api_error_shape(self):
        """an API error answer (JSON error shape) shows the API's message and code"""
        server = support.api()
        c = client(support.api_url(server))
        msg = self.assert_api_error(
            lambda: c.raw({**QAA, "bogus": "1"}, day(2021, 8, 1), day(2021, 9, 1), now=NOW),
            "Unsupported query parameters supplied.")
        self.assertIn("INVALID_QUERY", msg)
        self.assertIn("HTTP 400", msg)
        self.assert_api_error(
            lambda: c.raw({"station": "QAA2017-03", "serial": "NOPE"}, day(2021, 8, 1), day(2021, 9, 1), now=NOW),
            "SERIAL_NOT_FOUND")

    def test_error_in_one_chunk(self):
        """an error in any chunk fails the whole raw load with one message and one log line"""
        server = support.api()
        server.force = (504, {"error": {"code": "QUERY_TIMEOUT", "message": "Query took too long.",
                                        "details": {}}})
        c = client(support.api_url(server), raw_chunk_years=1)
        self.assert_api_error(lambda: c.raw(QAA, day(2015, 8, 1), day(2021, 9, 1), now=NOW),
                              "Query took too long. (QUERY_TIMEOUT, HTTP 504)")

    def test_invalid_json(self):
        """an answer that is not JSON, or not a JSON object, gives the 'unexpected answer' message"""
        server = support.api()
        c = client(support.api_url(server))
        server.force = (200, b"<html>maintenance</html>")
        self.assert_api_error(self.raw_call(c), texts.API_INVALID)
        server.force = (200, b"[1, 2]")
        self.assert_api_error(self.raw_call(c), texts.API_INVALID)

    def test_missing_values(self):
        """an answer without time, columns or values gives the 'unexpected answer' message"""
        server = support.api()
        c = client(support.api_url(server))
        for body in ({"time": [], "columns": []}, {"time": [], "values": []}, {"columns": [], "values": []}):
            with self.subTest(body=body):
                server.force = (200, body)
                msg = self.assert_api_error(self.raw_call(c), texts.API_INVALID)
                self.assertEqual(msg, texts.API_INVALID)

    def test_values_not_list_of_arrays(self):
        """values that are not one array per column, aligned with time, give the 'unexpected answer' message"""
        server = support.api()
        c = client(support.api_url(server))
        col = {"key": "k"}
        bad = [
            {"time": ["2021-08-01T00:00:00Z"], "columns": [col],
             "values": {"mean": [[1.0]], "min": [[1.0]], "max": [[1.0]], "count": [[1]]}},  # the daily shape
            {"time": ["2021-08-01T00:00:00Z"], "columns": [col], "values": [1.0]},          # not arrays
            {"time": ["2021-08-01T00:00:00Z"], "columns": [col], "values": "x"},
            {"time": ["2021-08-01T00:00:00Z"], "columns": [col], "values": [[1.0, 2.0]]},   # not aligned
            {"time": ["2021-08-01T00:00:00Z"], "columns": [col, col], "values": [[1.0]]},   # a column short
        ]
        for body in bad:
            with self.subTest(values=body["values"]):
                server.force = (200, body)
                self.assert_api_error(self.raw_call(c), texts.API_INVALID)

    def test_empty_answer_is_valid(self):
        """a window without data (no columns, no times) is a valid answer, not an error"""
        server = support.api()
        server.force = (200, {"time": [], "columns": [], "values": []})
        result = client(support.api_url(server)).raw(QAA, day(2021, 8, 1), day(2021, 9, 1), now=NOW)
        self.assertEqual(result.payloads[0]["values"], [])


if __name__ == "__main__":
    unittest.main()
