"""The raw endpoint of the fake API (tests/tsp/fake_api.py), which the other tests rely on: cut by
timestamp, the API's envelope and errors."""
import json
import unittest
import urllib.error
import urllib.parse
import urllib.request

import support

QAA = {"station": "QAA2017-03", "serial": "A522C4"}


def get(server, params, endpoint="raw"):
    """(status, JSON) of GET <fake API>/api/v2/measurements/<endpoint>?<params>."""
    url = f"{support.api_url(server)}/api/v2/measurements/{endpoint}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


class FakeRawTest(unittest.TestCase):

    def test_cut_by_timestamp(self):
        """the raw answer holds the timestamps in start..end, both inclusive, values aligned per column"""
        server = support.api()
        status, body = get(server, {**QAA, "start": "2021-08-10T06:00:00Z", "end": "2021-08-10T08:00:00Z"})
        self.assertEqual(status, 200)
        self.assertEqual(body["time"], ["2021-08-10T06:00:00Z", "2021-08-10T07:00:00Z", "2021-08-10T08:00:00Z"])
        self.assertEqual(len(body["values"]), len(body["columns"]))
        self.assertTrue(all(len(v) == 3 for v in body["values"]))
        self.assertEqual(body["meta"]["resolution"], "raw")
        self.assertEqual(body["meta"]["row_count"], 3)
        self.assertEqual(body["request"]["station"], "QAA2017-03")
        # between two measurements: nothing, and no columns
        _, body = get(server, {**QAA, "start": "2021-08-10T06:10:00Z", "end": "2021-08-10T06:50:00Z"})
        self.assertEqual((body["time"], body["columns"], body["values"]), ([], [], []))

    def test_whole_fixture_and_outside(self):
        """a wide window gives every recorded timestamp; a window outside the record gives an empty answer"""
        server = support.api()
        _, body = get(server, {**QAA, "start": "2021-01-01T00:00:00Z", "end": "2022-01-01T00:00:00Z"})
        self.assertEqual(len(body["time"]), 744)
        self.assertEqual(body["time"], sorted(body["time"]))
        _, body = get(server, {**QAA, "start": "2020-01-01T00:00:00Z", "end": "2020-02-01T00:00:00Z"})
        self.assertEqual(body["time"], [])

    def test_old_record(self):
        """the old record (KAN-OBO-B, 1968) is served raw too"""
        server = support.api()
        _, body = get(server, {"station": "KAN-OBO-B", "serial": "NoSerial-KAN-OBO-B",
                               "start": "1968-08-01T00:00:00Z", "end": "1968-08-03T00:00:00Z"})
        self.assertEqual(body["time"], ["1968-08-01T00:00:00Z", "1968-08-02T00:00:00Z", "1968-08-03T00:00:00Z"])

    def test_rejects_bad_requests(self):
        """unknown parameters, a missing or reversed period and unknown devices give the API's error envelope"""
        server = support.api()
        period = {"start": "2021-08-10T06:00:00Z", "end": "2021-08-10T08:00:00Z"}
        for params, status, code in [
            ({**QAA, **period, "bogus": "1"}, 400, "INVALID_QUERY"),
            ({**QAA, "start": period["start"]}, 400, "INVALID_QUERY"),
            ({**QAA, "start": period["end"], "end": period["start"]}, 400, "INVALID_QUERY"),
            ({**QAA, "start": "2021-08-10", "end": "2021-08-11"}, 400, "INVALID_QUERY"),
            ({**period}, 400, "INVALID_QUERY"),
            ({"station": "NOPE", "serial": "A522C4", **period}, 404, "STATION_NOT_FOUND"),
            ({"station": "QAA2017-03", "serial": "NOPE", **period}, 404, "SERIAL_NOT_FOUND"),
            ({"deveui": "nope", **period}, 404, "DEVEUI_NOT_FOUND"),
        ]:
            with self.subTest(params=params):
                got, body = get(server, params)
                self.assertEqual((got, body["error"]["code"]), (status, code))
                self.assertIn("message", body["error"])

    def test_device_without_recording(self):
        """a device of the metadata without recorded raw data answers with an empty payload"""
        server = support.api()
        _, body = get(server, {"station": "GIOS2023-07", "serial": "A5444C",
                               "start": "2023-09-19T00:00:00Z", "end": "2023-09-20T00:00:00Z"})
        self.assertEqual((body["time"], body["columns"], body["values"]), ([], [], []))

    def test_force_and_request_log(self):
        """raw requests are logged, and force_only='raw' forces only the raw endpoint"""
        server = support.api()
        server.force, server.force_only = (503, {"error": {"code": "X", "message": "down", "details": {}}}), "raw"
        period = {"start": "2021-08-10T06:00:00Z", "end": "2021-08-10T08:00:00Z"}
        self.assertEqual(get(server, {**QAA, **period})[0], 503)
        self.assertEqual(get(server, {**QAA, **period}, "daily")[0], 200)
        self.assertEqual(len(support.requests_to(server, "raw")), 1)
        self.assertEqual(len(support.requests_to(server, "daily")), 1)


if __name__ == "__main__":
    unittest.main()
