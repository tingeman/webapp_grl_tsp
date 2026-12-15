"""Stand-in for the monitoring_db read API, used by the unit tests (in a thread) and the smoke
tests (its own container, run with the image's python).

    python fake_api.py <fixtures-dir> [port] [host]       prints "fake_api listening on ..."

or in-process: make_server(fixtures_dir, port, host) returns a server (port 0: a free port,
see server.server_port) whose serve_forever() answers the requests.

The endpoints tsp's pages use (the v1 page at /app/tsp/v1/ and the tab page at /app/tsp/,
PLAN_tsp-tabs T6), under any prefix (http://host/api/... and the production form
http://host/mdb/api/... both work):

  GET <prefix>/api/v1/metadata             <fixtures-dir>/metadata.json (as recorded; the
                                           station/serial parameters are accepted, not applied)
  GET <prefix>/api/v2/metadata             <fixtures-dir>/metadata_v2.json, narrowed by
                                           station / serial / installation as the real API
  GET <prefix>/api/v2/measurements/daily   the recorded daily payloads of the selected devices
                                           (DATA below), cut to the requested period
  GET <prefix>/api/v2/measurements/raw     the recorded raw payloads (RAW_DATA below), cut to
                                           the requested timestamps

Both metadata files are trimmed from the production API's (tests/tsp/fixtures/README.md,
trim_metadata.py): the same stations, devices, sensors and ids.

Measurements: the selectors, their errors and the filters are the real API's, as
tests/nuki/fake_api.py implements them (imported from there, ``SHARED``: one implementation
of the rules): deveui, serial (+ station), station alone (every device of the station),
installation (alone, or with serial / station / deveui); the filters sensor_name,
sensor_name__in, sensor_type, timeseries_name, relative_z, relative_z_min/max; start and end
required, timezone-aware ISO 8601, inclusive. The data of a selected device is its recorded
payload (by (station identifier, serial)); a device without one answers with no columns.
The recorded columns (recorded before monitoring_db had installations, with the ids of the dev
database) are matched to the metadata by the device and the sensor and series names, and get
the metadata's ids, ``installation`` and ``role``; with an installation only its sensors'
columns are kept. Keys: "<sensor>__<series>", prefixed "<serial>__" (or "device<id>__") in
station mode (station given, or installation without deveui), as the real API. Several
devices' columns are merged on one time axis. Daily: the cut is by UTC day (a day is included
if it lies in [start date, end date]); raw: by timestamp. Only columns with data in the period
are returned. Errors are {"error": {"code", "message", "details"}} with the real status codes:
400 INVALID_QUERY / AMBIGUOUS_SELECTOR / SELECTOR_MISMATCH, 404 STATION_NOT_FOUND /
SERIAL_NOT_FOUND / DEVEUI_NOT_FOUND.

Test controls (in-process):
  server.requests       list of (path, {param: value}) received so far (every API request)
  server.headers        list of {header name (lower case): value}, one per entry of requests
                        (e.g. "authorization", to check the token the client sends)
  server.token          None (default): requests are answered with or without an Authorization
                        header (as the real API while tokens are optional); or a token: a
                        request without "Authorization: Bearer <that token>" gets 401
                        UNAUTHORIZED (as with API_TOKENS_REQUIRED). 403 via force.
  server.force          None, or (status, body): API requests are answered with that status
                        and body (a dict is sent as JSON, bytes as they are)
  server.force_only     None (all API requests) or "metadata" / "v2metadata" / "daily" / "raw":
                        what force applies to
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
import importlib.util
import json
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlparse


def _shared():
    """tests/nuki/fake_api.py (the real API's selector rules and errors), as a module of its
    own name (both files are called fake_api.py)."""
    path = Path(__file__).resolve().parent.parent / "nuki" / "fake_api.py"
    spec = importlib.util.spec_from_file_location("nuki_fake_api", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SHARED = _shared()

# (station, serial) -> recorded /daily payloads (tests/tsp/fixtures/, see its README); the
# stations by their current identifiers (GIOS-ITI: recorded as GIOS2023-07, its old identifier)
DATA = {
    ("QAA2017-03", "A522C4"): ["qaa2017-03_a522c4_2021.json"],
    ("GIOS-ITI", "A5444C"): ["gios2023-07_a5444c_2023a.json", "gios2023-07_a5444c_2023b.json"],
    ("KAN-OBO-B", "NoSerial-KAN-OBO-B"): ["kan-obo-b_1968.json"],
}

# (station, serial) -> recorded /raw payloads
RAW_DATA = {
    ("QAA2017-03", "A522C4"): ["qaa2017-03_a522c4_raw_2021-08.json"],
    ("KAN-OBO-B", "NoSerial-KAN-OBO-B"): ["kan-obo-b_raw_1968.json"],
}

METADATA_PARAMS = {"station", "serial"}
VALUE_KEYS = ("mean", "min", "max", "count")
FILTERS = ("sensor_name", "sensor_name__in", "sensor_type", "timeseries_name", "relative_z",
           "relative_z_min", "relative_z_max")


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

    def cut(self, first: datetime, last: datetime):
        """[(column, {day: (mean, min, max, count)})] of the UTC days first.date()..last.date()."""
        lo, hi = first.date().isoformat(), last.date().isoformat()
        out = []
        for c in self.columns:
            cells = {d: v for d, v in self.cells[c["key"]].items() if lo <= d <= hi}
            if cells:
                out.append((c, cells))
        return out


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

    def cut(self, first: datetime, last: datetime):
        """[(column, {time string: value})] for first <= t <= last."""
        out = []
        for c in self.columns:
            cells = {t.strftime("%Y-%m-%dT%H:%M:%SZ"): v for t, v in self.cells[c["key"]].items()
                     if first <= t <= last}
            if cells:
                out.append((c, cells))
        return out


class Index:
    """The v2 metadata's sensors by (device id, sensor name) and series by (sensor id, name)."""

    def __init__(self, meta):
        self.sensors = {(s["recording_device_id"], s["name"]): s for s in meta.get("sensors") or []}
        self.series = {(t["sensor_id"], t["name"]): t for t in meta.get("timeseries") or []}


def _column(index, device, col, f, installation, station_mode):
    """The column details of a recorded column of ``device`` as the real API gives them for
    this request, or None when the request leaves it out (not at the installation, filtered,
    not in the metadata)."""
    sensor = index.sensors.get((device["id"], col["sensor_name"]))
    series = index.series.get((sensor["id"], col["timeseries_name"])) if sensor else None
    if sensor is None or series is None:
        return None
    if installation is not None and sensor.get("installation") != installation["identifier"]:
        return None
    if not SHARED._sensor_matches(sensor, series, f):
        return None
    key = f"{sensor['name']}__{series['name']}"
    if station_mode:
        key = f"{device.get('serial') or 'device%d' % device['id']}__{key}"
    return dict(col, key=key, recording_device_id=device["id"], recording_device_serial=device.get("serial"),
                sensor_id=sensor["id"], sensor_type=sensor.get("type"), relative_z=sensor.get("relative_z"),
                installation=sensor.get("installation"), role=sensor.get("role"), timeseries_id=series["id"])


def _measurements(server, params, kind):
    """(status, body) of /daily (kind "daily") or /raw ("raw")."""
    meta = server.fixtures["metadata_v2"]
    try:
        f = SHARED.parse_measurement_request(params)
        devices, station_obj, installation_obj = SHARED.resolve_selection(
            meta, f["deveui"], f["serial"], f["station"], f["installation"])
    except SHARED.ApiError as exc:
        return exc.response
    station_mode = bool(f["station"] or (f["installation"] and not f["deveui"]))
    recordings = server.fixtures[kind]
    found = []      # (column details, cells)
    for device in devices:
        rec = recordings.get((device.get("station_identifier"), device.get("serial")))
        if rec is None:
            continue
        for col, cells in rec.cut(f["start"], f["end"]):
            detail = _column(server.index, device, col, f, installation_obj, station_mode)
            if detail is not None:
                found.append((detail, cells))
    axis = sorted({t for _d, cells in found for t in cells})
    columns = [d for d, _c in found]
    if kind == "daily":
        values = {k: [] for k in VALUE_KEYS}
        for _d, cells in found:
            for n, k in enumerate(VALUE_KEYS):
                values[k].append([cells[t][n] if t in cells else (0 if k == "count" else None) for t in axis])
    else:
        values = [[cells.get(t) for t in axis] for _d, cells in found]
    aliases = {}
    if SHARED.station_alias(f["station"], station_obj):
        aliases["station_alias"] = SHARED.station_alias(f["station"], station_obj)
    if SHARED.installation_alias(f["installation"], installation_obj):
        aliases["installation_alias"] = SHARED.installation_alias(f["installation"], installation_obj)
    return 200, {
        "request": {"deveui": f["deveui"], "serial": f["serial"], "station": f["station"],
                    "installation": f["installation"], "start": params["start"], "end": params["end"],
                    "filters": {k: f[k] for k in FILTERS}},
        "time": axis, "columns": columns, "values": values,
        "meta": {"row_count": len(axis), "column_count": len(columns), "format": "columnar",
                 "resolution": kind, "sorted": "timestamp_asc", "timezone": "UTC",
                 "column_key_source": "canonical_db_fields",
                 "column_key_pattern": ("<device>__<sensor.name>__<timeseries.name>" if station_mode
                                        else "<sensor.name>__<timeseries.name>"),
                 "calibrated": f["calibrated"]},
        **aliases,
    }


def daily(server, params):
    return _measurements(server, params, "daily")


def raw(server, params):
    return _measurements(server, params, "raw")


def metadata(server, params):
    unknown = sorted(set(params) - METADATA_PARAMS)
    if unknown:
        return _error(400, "INVALID_QUERY", "Unsupported query parameters supplied.", {"params": unknown})
    return 200, server.fixtures["metadata"]


def metadata_v2(server, params):
    """The v2 metadata, narrowed by station / serial / installation (the real API's rules,
    SHARED._metadata; the first/last measurement times are the recorded production ones)."""
    return SHARED._metadata({"metadata": server.fixtures["metadata_v2"]}, params, include_times=False)


# (path suffix, handler, endpoint name for force_only)
ROUTES = [
    ("/api/v1/metadata", metadata, "metadata"),
    ("/api/v2/metadata", metadata_v2, "v2metadata"),
    ("/api/v2/measurements/daily", daily, "daily"),
    ("/api/v2/measurements/raw", raw, "raw"),
]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet; the command line logs REQ lines instead
        pass

    def _send(self, status, body):
        raw_body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if isinstance(body, dict) and ("station_alias" in body or "installation_alias" in body):
            self.send_header("Deprecation", "true")
        self.send_header("Content-Length", str(len(raw_body)))
        self.end_headers()
        self.wfile.write(raw_body)

    def do_GET(self):
        url = urlparse(self.path)
        params = dict(parse_qsl(url.query, keep_blank_values=True))
        srv = self.server
        if url.path == "/__delay":     # smoke runs only: the app container sets the delay
            srv.delay = float(params.get("s", 0))
            self._send(200, {"delay": srv.delay})
            return
        route = next((r for r in ROUTES if url.path.endswith(r[0])), None)
        if route is None:
            self._send(404, b"not found")
            return
        _suffix, handler, endpoint = route
        with srv.lock:
            srv.requests.append((url.path, params))
            srv.headers.append({k.lower(): v for k, v in self.headers.items()})
            srv.inflight += 1
            srv.max_inflight = max(srv.max_inflight, srv.inflight)
        if srv.verbose:
            print(f"REQ {self.path}", flush=True)
        try:
            if srv.delay:
                time.sleep(srv.delay)
            refused = SHARED.token_refused(srv.token, self.headers.get("Authorization"))
            if refused is not None:
                result = refused
            elif srv.force is not None and srv.force_only in (None, endpoint):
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
        "metadata_v2": read("metadata_v2.json"),
        "daily": {key: Recording([read(n) for n in names]) for key, names in DATA.items()},
        "raw": {key: RawRecording([read(n) for n in names]) for key, names in RAW_DATA.items()},
    }


def make_server(fixtures_dir, port=0, host="127.0.0.1", verbose=False):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.fixtures = load_fixtures(fixtures_dir)
    server.index = Index(server.fixtures["metadata_v2"])
    server.lock = threading.Lock()
    server.verbose = verbose

    def reset():
        with server.lock:
            server.requests = []
            server.headers = []
            server.token = None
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
