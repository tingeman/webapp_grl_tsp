"""Development tool: records the test fixtures from the monitoring_db dev API.

Not used by the tests. Run it on the workstation with the monitoring_db dev stack up
(http://localhost:8099, see the monitoring_db repository, docs/development_workflow.md):

    python tests/tsp/fixtures/record.py                     # record every payload below
    python tests/tsp/fixtures/record.py <file name>...      # only these
    python tests/tsp/fixtures/record.py --base-url http://host:port

Each daily fixture is the JSON of one GET /api/v2/measurements/daily request, exactly as
served apart from mean/min/max rounded to 3 decimals, written compact (no indentation). Each raw fixture
(RAW_FIXTURES) is the same for GET /api/v2/measurements/raw, with the values (a list of
arrays, one per column) rounded to 3 decimals. The
API defaults apply (calibrated=true, include_masked=false). metadata.json is GET
/api/v1/metadata?station=<s> for each station of METADATA_STATIONS, the lists merged in that
order (a trimmed copy of the full metadata, entries as served). Update
tests/tsp/fixtures/README.md (date, values) after re-recording.

Since PLAN_tsp-tabs T6 the committed metadata.json and metadata_v2.json are trimmed from the
production metadata by trim_metadata.py (the tab page needs installations, old identifiers
and the v2 metadata, consistent with each other). This script records metadata.json only
when it is named (``record.py metadata.json``); that overwrites the trimmed one, so do it
only to go back to the dev stack's metadata.

Standard library only.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DECIMALS = 3

# file name -> query parameters of /api/v2/measurements/daily
FIXTURES = {
    # Golden fixture: the hydrological year 2021-22 of the pypf poster figure. "end" is
    # inclusive, so the payload also holds a partial day 2022-08-01 (the 00:00 value).
    "qaa2017-03_a522c4_2021.json": {
        "station": "QAA2017-03", "serial": "A522C4",
        "start": "2021-08-01T00:00:00Z", "end": "2022-08-01T00:00:00Z"},
    # Two consecutive, non-overlapping chunks of an incomplete year (data from 2023-09-19;
    # the sensors at 4-40 m only until 2023-10-08).
    "gios2023-07_a5444c_2023a.json": {
        "station": "GIOS2023-07", "serial": "A5444C",
        "start": "2023-08-01T00:00:00Z", "end": "2023-10-31T23:59:59Z"},
    "gios2023-07_a5444c_2023b.json": {
        "station": "GIOS2023-07", "serial": "A5444C",
        "start": "2023-11-01T00:00:00Z", "end": "2024-01-31T23:59:59Z"},
    # Old record (one reading a day, 1967-1970): two months, for the "Full record" tests.
    "kan-obo-b_1968.json": {
        "station": "KAN-OBO-B", "serial": "NoSerial-KAN-OBO-B",
        "start": "1968-08-01T00:00:00Z", "end": "1968-09-30T23:59:59Z"},
}

# file name -> query parameters of /api/v2/measurements/raw
RAW_FIXTURES = {
    # One month of hourly data of the golden station (full resolution tests).
    "qaa2017-03_a522c4_raw_2021-08.json": {
        "station": "QAA2017-03", "serial": "A522C4",
        "start": "2021-08-01T00:00:00Z", "end": "2021-08-31T23:59:59Z"},
    # The same window as kan-obo-b_1968.json (old record, one reading a day), raw.
    "kan-obo-b_raw_1968.json": {
        "station": "KAN-OBO-B", "serial": "NoSerial-KAN-OBO-B",
        "start": "1968-08-01T00:00:00Z", "end": "1968-09-30T23:59:59Z"},
}

# metadata.json: these stations' metadata, merged. QAA2017-03, GIOS2023-07 and KAN-OBO-B have
# data fixtures; ILU16013T has two loggers; KAN2005-01 has two loggers, of which only one has
# ground temperature sensors below the surface (the Agilent logger's are above it);
# SIS2024-01 has a logger without a serial (deveui only) and no GroundTemperature series
# (excluded from the borehole list).
METADATA = "metadata.json"
METADATA_STATIONS = ["QAA2017-03", "GIOS2023-07", "KAN-OBO-B", "ILU16013T", "KAN2005-01",
                     "SIS2024-01"]
METADATA_LISTS = ["stations", "recording_devices", "sensors", "timeseries"]


def _round(v):
    return round(v, DECIMALS) if isinstance(v, float) else v


def record(base_url: str, name: str) -> int:
    raw = name in RAW_FIXTURES
    query = RAW_FIXTURES[name] if raw else FIXTURES[name]
    endpoint = "raw" if raw else "daily"
    url = base_url.rstrip("/") + f"/api/v2/measurements/{endpoint}?" + urllib.parse.urlencode(query)
    with urllib.request.urlopen(url, timeout=60) as resp:
        payload = json.load(resp)
    if raw:
        payload["values"] = [[_round(v) for v in col] for col in payload["values"]]
    else:
        for k in ("mean", "min", "max"):
            payload["values"][k] = [[_round(v) for v in col] for col in payload["values"][k]]
    text = json.dumps(payload, separators=(",", ":"))
    (HERE / name).write_text(text + "\n", encoding="utf-8")
    print(f"{name}: {len(payload['time'])} {'timestamps' if raw else 'days'}, "
          f"{len(payload['columns'])} columns, "
          f"{len(text) // 1024} KB  <- {url}")
    return 0


def record_metadata(base_url: str) -> int:
    merged = {k: [] for k in METADATA_LISTS}
    types = set()
    for station in METADATA_STATIONS:
        url = base_url.rstrip("/") + "/api/v1/metadata?" + urllib.parse.urlencode({"station": station})
        with urllib.request.urlopen(url, timeout=60) as resp:
            payload = json.load(resp)
        for k in METADATA_LISTS:
            merged[k].extend(payload[k])
        types.update(payload.get("sensor_types") or [])
    merged["sensor_types"] = sorted(types)
    text = json.dumps(merged, separators=(",", ":"))
    (HERE / METADATA).write_text(text + "\n", encoding="utf-8")
    print(f"{METADATA}: {len(merged['stations'])} stations, {len(merged['recording_devices'])} "
          f"devices, {len(merged['sensors'])} sensors, {len(text) // 1024} KB")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="fixture file names (default: all)")
    ap.add_argument("--base-url", default="http://localhost:8099")
    args = ap.parse_args(argv)
    unknown = [n for n in args.names if n not in FIXTURES and n not in RAW_FIXTURES and n != METADATA]
    if unknown:
        ap.error("unknown fixture(s): " + ", ".join(unknown))
    for name in args.names or [*FIXTURES, *RAW_FIXTURES]:
        if name == METADATA:
            record_metadata(args.base_url)
        else:
            record(args.base_url, name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
