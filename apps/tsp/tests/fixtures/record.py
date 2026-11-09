"""Development tool: records the test fixtures from the monitoring_db dev API.

Not used by the tests. Run it on the workstation with the monitoring_db dev stack up
(http://localhost:8099, see the monitoring_db repository, docs/development_workflow.md):

    python tests/fixtures/record.py                     # record every fixture below
    python tests/fixtures/record.py <file name>...      # only these
    python tests/fixtures/record.py --base-url http://host:port

Each fixture is the JSON of one GET /api/v2/measurements/daily request, exactly as served
apart from mean/min/max rounded to 3 decimals, written compact (no indentation). The API
defaults apply (calibrated=true, include_masked=false). Update tests/fixtures/README.md
(date, values) after re-recording.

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
}


def _round(v):
    return round(v, DECIMALS) if isinstance(v, float) else v


def record(base_url: str, name: str) -> int:
    url = base_url.rstrip("/") + "/api/v2/measurements/daily?" + urllib.parse.urlencode(FIXTURES[name])
    with urllib.request.urlopen(url, timeout=60) as resp:
        payload = json.load(resp)
    for k in ("mean", "min", "max"):
        payload["values"][k] = [[_round(v) for v in col] for col in payload["values"][k]]
    text = json.dumps(payload, separators=(",", ":"))
    (HERE / name).write_text(text + "\n", encoding="utf-8")
    print(f"{name}: {len(payload['time'])} days, {len(payload['columns'])} columns, "
          f"{len(text) // 1024} KB  <- {url}")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*", help="fixture file names (default: all)")
    ap.add_argument("--base-url", default="http://localhost:8099")
    args = ap.parse_args(argv)
    unknown = [n for n in args.names if n not in FIXTURES]
    if unknown:
        ap.error("unknown fixture(s): " + ", ".join(unknown))
    for name in args.names or FIXTURES:
        record(args.base_url, name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
