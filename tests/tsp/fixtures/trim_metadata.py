"""Development tool: writes metadata.json and metadata_v2.json of this folder, trimmed from a
download of the whole v1 and v2 metadata of the monitoring_db read API.

Not used by the tests. Download the two files once (metadata only, no measurements, no
token needed), then run it on the workstation:

    curl -o meta_v1.json http://<data02-host>/mdb/api/v1/metadata
    curl -o meta_v2.json http://<data02-host>/mdb/api/v2/metadata
    python tests/tsp/fixtures/trim_metadata.py meta_v1.json meta_v2.json

Kept: the stations of STATIONS (by identifier), their recording devices, the sensors of those
devices and the time series of those sensors, entries exactly as served (v2: with
first/last_measurement_time), except the stations' and installations' "location": replaced by
the made-up ones of LOCATIONS (so a new trim keeps them, and no real position gets in); ``sensor_types`` is the sorted set of the kept sensors' types.
Both files are written compact (no indentation). Update tests/tsp/fixtures/README.md (source,
date) after a new trim.

Standard library only.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# QAA2017-03, GIOS-ITI (installation GIOS2023-07, the old identifier of the station),
# KAN-OBO-B: the stations of the recorded payloads; ILU16013T: two loggers; KAN2005-01: two
# loggers, only one with ground temperature sensors below the surface; NUKI-SIS-M9: a mast
# and two boreholes, old identifiers (SIS2024-03, NUKI2026-M9), a logger without a serial;
# GIOS-SIS: installation SIS2021-01, which is also an old identifier of the station.
STATIONS = ["QAA2017-03", "GIOS-ITI", "KAN-OBO-B", "ILU16013T", "KAN2005-01", "NUKI-SIS-M9",
            "GIOS-SIS"]
OUT = {"v1": "metadata.json", "v2": "metadata_v2.json"}


def loc(lat, lon, elevation=None, quality=None):
    return {"lat": lat, "lon": lon, "elevation": elevation, "position_quality": quality}


# Locations (PLAN_station-map T2): MADE-UP coordinates near the real sites, never the served
# ones (no real positions in the fixtures, roadmap R24). ILU16013T has none; the boreholes of
# NUKI-SIS-M9 have their own (INSTALLATION_LOCATIONS), every other installation the station's
# (its effective location, as the API serves it).
LOCATIONS = {
    "QAA2017-03": loc(70.6012, -52.1187, 41.0, "GNSS Code"),
    "GIOS-ITI": loc(69.2471, -51.0623, 32.5, "GNSS Fixed"),
    "KAN-OBO-B": loc(67.0153, -50.6894, None, "Approximate"),
    "ILU16013T": None,
    "KAN2005-01": loc(66.9921, -50.9318, 210.0, "Digitized"),
    "NUKI-SIS-M9": loc(66.9402, -53.6655, 18.0, "GNSS Fixed"),
    "GIOS-SIS": loc(66.9618, -53.7012, 35.0, "Unknown"),
}
INSTALLATION_LOCATIONS = {
    "SIS2024-03": loc(66.94071, -53.66412, 17.2, "GNSS Differential"),
    "SIS2026-02": loc(66.94055, -53.66498, 17.6, "GNSS Fixed"),
}


def with_locations(station: dict) -> dict:
    """The station entry with the made-up "location" of LOCATIONS, its installations with theirs."""
    where = LOCATIONS.get(station["identifier"])
    return dict(station, location=where,
                installations=[dict(i, location=INSTALLATION_LOCATIONS.get(i["identifier"], where))
                               for i in station.get("installations") or []])


def trim(meta: dict, stations=STATIONS) -> dict:
    """The metadata of ``stations`` only (see the module docstring)."""
    by_ident = {s["identifier"]: s for s in meta["stations"]}
    missing = [s for s in stations if s not in by_ident]
    if missing:
        raise SystemExit(f"not in the metadata: {', '.join(missing)}")
    kept = [with_locations(by_ident[s]) for s in stations]
    station_ids = {s["id"] for s in kept}
    devices = [d for d in meta["recording_devices"] if d["station_id"] in station_ids]
    device_ids = {d["id"] for d in devices}
    sensors = [s for s in meta["sensors"] if s["recording_device_id"] in device_ids]
    sensor_ids = {s["id"] for s in sensors}
    series = [t for t in meta["timeseries"] if t["sensor_id"] in sensor_ids]
    return {"stations": kept, "recording_devices": devices, "sensors": sensors, "timeseries": series,
            "sensor_types": sorted({s["type"] for s in sensors if s.get("type")})}


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("v1", help="the whole GET /api/v1/metadata (JSON file)")
    ap.add_argument("v2", help="the whole GET /api/v2/metadata (JSON file)")
    args = ap.parse_args(argv)
    for version, path in (("v1", args.v1), ("v2", args.v2)):
        meta = trim(json.loads(Path(path).read_text(encoding="utf-8")))
        text = json.dumps(meta, separators=(",", ":"), ensure_ascii=False)
        (HERE / OUT[version]).write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{OUT[version]}: {len(meta['stations'])} stations, {len(meta['recording_devices'])} devices, "
              f"{len(meta['sensors'])} sensors, {len(meta['timeseries'])} series, {len(text) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
