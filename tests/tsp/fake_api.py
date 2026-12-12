"""Stand-in for the monitoring_db read API, used by the unit tests (in a thread) and the smoke
tests (its own container, run with the image's python).

    python fake_api.py <fixtures-dir> [port] [host]       prints "fake_api listening on ..."

or in-process: make_server(fixtures_dir, port, host) returns a server (port 0: a free port,
see server.server_port) whose serve_forever() answers the requests.

The endpoints the app uses, under any prefix (http://host/api/... and the production
form http://host/mdb/api/... both work):

  GET <prefix>/api/v1/metadata             <fixtures-dir>/metadata.json (as recorded; the
                                           station/serial parameters are accepted, not applied)
  GET <prefix>/api/v2/measurements/daily   the recorded daily payloads of the device (DATA
                                           below), merged, cut to the requested period
  GET <prefix>/api/v2/measurements/raw     the recorded raw payloads of the device (RAW_DATA
                                           below), merged, cut to the requested timestamps

The daily answer has the API's shape (request, time, columns, values {mean, min, max,
count}, meta). Like the real API, start and end are inclusive and required, unknown
parameters are refused, and only columns with data in the period are returned. The
recorded payloads are daily aggregates, so the cut is by UTC day: a day is included if it
lies in [start date, end date]. The raw answer has the same envelope (values: a list of
arrays, one per column, aligned with time; resolution "raw"); the cut is by timestamp,
start and end inclusive, and a column appears only if it has a value in the window. A device of the metadata without recorded data answers with
an empty payload. Errors are {"error": {"code", "message", "details"}} with the real status
codes: 400 INVALID_QUERY, 404 STATION_NOT_FOUND / SERIAL_NOT_FOUND / DEVEUI_NOT_FOUND.

Test controls (in-process):
  server.requests       list of (path, {param: value}) received so far
  server.force          None, or (status, body): API requests are answered with that status
                        and body (a dict is sent as JSON, bytes as they are)
  server.force_only     None (all API requests) or "metadata" / "daily" / "raw": what force applies to
  server.delay          seconds to wait before answering an API request (default 0);
                        over HTTP: GET /__delay?s=<seconds> (used by the smoke concurrency check)
  server.max_inflight   the most API requests that were being answered at the same time (from
                        arrival until the answer is about to be written: a client that has read
                        an answer may send its next request before this handler thread has
                        finished, which must not count as a third request in flight)
  server.reset()        clears all of the above

Only the standard library is used. From the command line, each request is logged to stdout
as "REQ <path>?<query>".
"""
import json
import sys
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

# (station, serial) -> recorded /daily payloads (tests/tsp/fixtures/, see its README)
DATA = {
    ("QAA2017-03", "A522C4"): ["qaa2017-03_a522c4_2021.json"],
    ("GIOS2023-07", "A5444C"): ["gios2023-07_a5444c_2023a.json", "gios2023-07_a5444c_2023b.json"],
    ("KAN-OBO-B", "NoSerial-KAN-OBO-B"): ["kan-obo-b_1968.json"],
}

# (station, serial) -> recorded /raw payloads
RAW_DATA = {
    ("QAA2017-03", "A522C4"): ["qaa2017-03_a522c4_raw_2021-08.json"],
    ("KAN-OBO-B", "NoSerial-KAN-OBO-B"): ["kan-obo-b_raw_1968.json"],
}

DAILY_PARAMS = {
    "deveui", "serial", "station", "start", "end", "sensor_name", "sensor_name__in",
    "sensor_type", "timeseries_name", "relative_z", "relative_z_min", "relative_z_max",
    "include_masked", "calibrated",
}
METADATA_PARAMS = {"station", "serial"}
VALUE_KEYS = ("mean", "min", "max", "count")


def _error(status, code, message, details=None):
    return status, {"error": {"code": code, "message": message, "details": details or {}}}


def _parse_time(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("naive")
    return t


class Recording:
    """The merged daily payloads of one device: columns (in order) and per key and day the
    four values."""

    def __init__(self, payloads):
        self.columns = []
        self.cells = {}          # key -> {day: (mean, min, max, count)}
        for p in payloads:
            for i, col in enumerate(p["columns"]):
                key = col["key"]
                if key not in self.cells:
                    self.columns.append(col)
                    self.cells[key] = {}
                for j, day in enumerate(p["time"]):
                    count = p["values"]["count"][i][j]
                    if count:
                        self.cells[key][day] = tuple(p["values"][k][i][j] for k in VALUE_KEYS)

    def payload(self, first: date, last: date):
        lo, hi = first.isoformat(), last.isoformat()
        cols = [c for c in self.columns if any(lo <= d <= hi for d in self.cells[c["key"]])]
        days = sorted({d for c in cols for d in self.cells[c["key"]] if lo <= d <= hi})
        values = {k: [] for k in VALUE_KEYS}
        for c in cols:
            cells = self.cells[c["key"]]
            for n, k in enumerate(VALUE_KEYS):
                values[k].append([cells[d][n] if d in cells else (0 if k == "count" else None)
                                  for d in days])
        return days, cols, values


class RawRecording:
    """The merged raw payloads of one device: columns (in order) and per key and timestamp
    the value (cells without a value are left out)."""

    def __init__(self, payloads):
        self.columns = []
        self.cells = {}          # key -> {datetime: value}
        for p in payloads:
            times = [_parse_time(t) for t in p["time"]]
            for i, col in enumerate(p["columns"]):
                key = col["key"]
                if key not in self.cells:
                    self.columns.append(col)
                    self.cells[key] = {}
                for t, v in zip(times, p["values"][i]):
                    if v is not None:
                        self.cells[key][t] = v

    def payload(self, first: datetime, last: datetime):
        """(times as ISO strings, columns, values) for first <= t <= last."""
        cols = [c for c in self.columns if any(first <= t <= last for t in self.cells[c["key"]])]
        times = sorted({t for c in cols for t in self.cells[c["key"]] if first <= t <= last})
        values = [[self.cells[c["key"]].get(t) for t in times] for c in cols]
        return [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times], cols, values


def _device(server, params):
    """((station, serial), None) for the device the parameters select, or (None, error)."""
    meta = server.fixtures["metadata"]
    station, serial, deveui = params.get("station"), params.get("serial"), params.get("deveui")
    if deveui:
        if station or serial:
            return None, _error(400, "INVALID_QUERY", "deveui cannot be combined with serial or station.")
        devs = [d for d in meta["recording_devices"] if d["deveui"] == deveui]
        if not devs:
            return None, _error(404, "DEVEUI_NOT_FOUND", "Recording device not found.", {"deveui": deveui})
        return (devs[0]["station_identifier"], devs[0]["serial"]), None
    if station and serial:
        if not any(s["identifier"] == station for s in meta["stations"]):
            return None, _error(404, "STATION_NOT_FOUND", "Station not found.", {"station": station})
        if not any(d["station_identifier"] == station and d["serial"] == serial
                   for d in meta["recording_devices"]):
            return None, _error(404, "SERIAL_NOT_FOUND", "Recording device not found.",
                                {"serial": serial, "station": station})
        return (station, serial), None
    return None, _error(400, "INVALID_QUERY", "The fake API needs station and serial, or deveui.")


def _check_query(params):
    """((start, end), None) or (None, error): the checks the daily and raw endpoints share."""
    unknown = sorted(set(params) - DAILY_PARAMS)
    if unknown:
        return None, _error(400, "INVALID_QUERY", "Unsupported query parameters supplied.", {"params": unknown})
    if not params.get("start") or not params.get("end"):
        return None, _error(400, "INVALID_QUERY", "start and end are required.")
    try:
        start, end = _parse_time(params["start"]), _parse_time(params["end"])
    except ValueError:
        return None, _error(400, "INVALID_QUERY", "start and end must be ISO 8601 datetimes with a timezone.")
    if start > end:
        return None, _error(400, "INVALID_QUERY", "start must not be after end.")
    return (start, end), None


def raw(server, params):
    period, err = _check_query(params)
    if err:
        return err
    key, err = _device(server, params)
    if err:
        return err
    rec = server.fixtures["raw"].get(key)
    times, cols, values = rec.payload(*period) if rec else ([], [], [])
    return 200, {
        "request": {"deveui": params.get("deveui"), "serial": params.get("serial"),
                    "station": params.get("station"),
                    "start": params["start"], "end": params["end"], "filters": {}},
        "time": times, "columns": cols, "values": values,
        "meta": {"row_count": len(times), "column_count": len(cols), "format": "columnar",
                 "resolution": "raw", "sorted": "timestamp_asc", "timezone": "UTC",
                 "calibrated": params.get("calibrated", "true") != "false"},
    }


def daily(server, params):
    period, err = _check_query(params)
    if err:
        return err
    key, err = _device(server, params)
    if err:
        return err
    start, end = period
    deveui, serial, station = params.get("deveui"), params.get("serial"), params.get("station")
    rec = server.fixtures["daily"].get(key)
    days, cols, values = rec.payload(start.date(), end.date()) if rec else ([], [], {k: [] for k in VALUE_KEYS})
    return 200, {
        "request": {"deveui": deveui, "serial": serial, "station": station,
                    "start": params["start"], "end": params["end"], "filters": {}},
        "time": days, "columns": cols, "values": values,
        "meta": {"row_count": len(days), "column_count": len(cols), "format": "columnar",
                 "resolution": "daily", "sorted": "timestamp_asc", "timezone": "UTC",
                 "calibrated": params.get("calibrated", "true") != "false"},
    }


def metadata(server, params):
    unknown = sorted(set(params) - METADATA_PARAMS)
    if unknown:
        return _error(400, "INVALID_QUERY", "Unsupported query parameters supplied.", {"params": unknown})
    return 200, server.fixtures["metadata"]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet; the command line logs REQ lines instead
        pass

    def _send(self, status, body):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        url = urlparse(self.path)
        params = dict(parse_qsl(url.query, keep_blank_values=True))
        srv = self.server
        if url.path == "/__delay":     # smoke runs only: the app container sets the delay
            srv.delay = float(params.get("s", 0))
            self._send(200, {"delay": srv.delay})
            return
        if url.path.endswith("/api/v1/metadata"):
            handler, endpoint = metadata, "metadata"
        elif url.path.endswith("/api/v2/measurements/daily"):
            handler, endpoint = daily, "daily"
        elif url.path.endswith("/api/v2/measurements/raw"):
            handler, endpoint = raw, "raw"
        else:
            self._send(404, b"not found")
            return
        with srv.lock:
            srv.requests.append((url.path, params))
            srv.inflight += 1
            srv.max_inflight = max(srv.max_inflight, srv.inflight)
        if srv.verbose:
            print(f"REQ {self.path}", flush=True)
        try:
            if srv.delay:
                time.sleep(srv.delay)
            if srv.force is not None and srv.force_only in (None, endpoint):
                result = srv.force
            else:
                result = handler(srv, params)
        finally:
            with srv.lock:
                srv.inflight -= 1
        try:
            self._send(*result)
        except OSError:      # the client gave up (timeout test)
            pass


def load_fixtures(fixtures_dir):
    d = Path(fixtures_dir)
    read = lambda name: json.loads((d / name).read_text(encoding="utf-8"))  # noqa: E731
    return {
        "metadata": read("metadata.json"),
        "daily": {key: Recording([read(n) for n in names]) for key, names in DATA.items()},
        "raw": {key: RawRecording([read(n) for n in names]) for key, names in RAW_DATA.items()},
    }


def make_server(fixtures_dir, port=0, host="127.0.0.1", verbose=False):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.fixtures = load_fixtures(fixtures_dir)
    server.lock = threading.Lock()
    server.verbose = verbose

    def reset():
        with server.lock:
            server.requests = []
            server.force = None
            server.force_only = None
            server.delay = 0
            server.max_inflight = server.inflight   # requests of an earlier test may still run
    server.reset = reset
    server.inflight = 0
    reset()
    return server


def main(argv):
    if not argv or len(argv) > 3:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    port = int(argv[1]) if len(argv) > 1 else 8099
    host = argv[2] if len(argv) > 2 else "0.0.0.0"
    server = make_server(argv[0], port, host, verbose=True)
    print(f"fake_api listening on {host}:{server.server_port}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
