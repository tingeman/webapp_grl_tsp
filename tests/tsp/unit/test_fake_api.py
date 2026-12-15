"""The fake API (tests/tsp/fake_api.py), which the other tests rely on: the raw endpoint (cut by
timestamp, the API's envelope and errors) and what the tab page asks (PLAN_tsp-tabs T6): the v2
metadata of a station, installation and filtered requests in station mode."""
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


def metadata_v2(server, params):
    url = f"{support.api_url(server)}/api/v2/metadata?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


class FakeTabPageTest(unittest.TestCase):
    PERIOD = {"start": "2021-08-01T00:00:00Z", "end": "2021-08-31T23:59:59Z"}

    def test_installation_mode(self):
        """installation=: the installation's columns only, keys prefixed with the serial, the metadata's ids, installation and role in the column details"""
        server = support.api()
        status, body = get(server, {"installation": "QAA2017-03", **self.PERIOD}, "daily")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["columns"]), 20)
        self.assertEqual(len(body["time"]), 31)
        for c in body["columns"]:
            self.assertTrue(c["key"].startswith("A522C4__GroundTemp"), c["key"])
            self.assertEqual((c["installation"], c["role"], c["recording_device_id"]), ("QAA2017-03", "measurement", 93))
        self.assertEqual(body["request"]["installation"], "QAA2017-03")
        status, body = get(server, {"installation": "QAA2017-03", "station": "QAA2017-03", "serial": "A522C4",
                                    **self.PERIOD}, "raw")
        self.assertEqual((status, len(body["columns"]), len(body["time"])), (200, 20, 744))
        self.assertEqual(get(server, {"installation": "NOPE", **self.PERIOD})[1]["error"]["code"], "STATION_NOT_FOUND")
        self.assertEqual(get(server, {"installation": "QAA2017-03", "station": "GIOS-ITI", **self.PERIOD})[1]
                         ["error"]["code"], "SELECTOR_MISMATCH")

    def test_filtered(self):
        """station= with sensor_name__in (and timeseries_name): only those sensors' columns, in station mode"""
        server = support.api()
        _, body = get(server, {"station": "QAA2017-03", "serial": "A522C4", "sensor_name__in": "BatteryVoltage,LoggerTemperature",
                               **self.PERIOD}, "daily")
        self.assertEqual([c["key"] for c in body["columns"]],
                         ["A522C4__BatteryVoltage__BatteryVoltage", "A522C4__LoggerTemperature__LoggerTemperature"])
        self.assertEqual({c["installation"] for c in body["columns"]}, {None})
        _, body = get(server, {"station": "QAA2017-03", "sensor_name__in": "GroundTemp01,GroundTemp02",
                               "timeseries_name": "GroundTemperature", **self.PERIOD}, "daily")
        self.assertEqual(len(body["columns"]), 2)

    def test_v2_metadata(self):
        """the v2 metadata of one station (with an old identifier: the station's), with the measurement times; an unknown station: 404"""
        server = support.api()
        status, body = metadata_v2(server, {"station": "NUKI-SIS-M9"})
        self.assertEqual(status, 200)
        self.assertEqual([s["identifier"] for s in body["stations"]], ["NUKI-SIS-M9"])
        self.assertEqual([i["identifier"] for i in body["stations"][0]["installations"]],
                         ["NUKI-SIS-M9-MAST", "SIS2024-03", "SIS2026-02"])
        self.assertEqual(len(body["recording_devices"]), 2)
        self.assertTrue(all(d["first_measurement_time"] for d in body["recording_devices"]))
        _, body = metadata_v2(server, {"station": "SIS2021-01"})
        self.assertEqual(body["stations"][0]["identifier"], "GIOS-SIS")
        self.assertEqual(body["station_alias"], {"requested": "SIS2021-01", "station": "GIOS-SIS"})
        self.assertEqual(metadata_v2(server, {"station": "NOPE"})[0], 404)
        self.assertEqual(len(support.requests_to(server, "v2metadata")), 3)


if __name__ == "__main__":
    unittest.main()
