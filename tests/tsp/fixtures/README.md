# Test fixtures

Payloads of the monitoring_db read API (`GET /api/v2/measurements/daily` and `/raw`), recorded from the
monitoring_db dev stack (`http://localhost:8099`) on 2026-11-10 with `record.py` in this
folder (a development tool, not used by the tests), and the metadata (`metadata.json`,
`metadata_v2.json`), trimmed from the production API's on 2026-12-15 with `trim_metadata.py`
(also a development tool). They are kept exactly as served, apart
from `mean`/`min`/`max` rounded to 3 decimals and compact JSON. API defaults:
`calibrated=true`, `include_masked=false`. The QAA2017-03 columns have `"calibration": null`
(served uncalibrated); the GIOS2023-07 ground temperature columns carry calibration offsets
that the API has already applied. The app uses the values as served either way.

| File | Request (`station`, `serial`, `start`, `end`) | Content |
|---|---|---|
| `qaa2017-03_a522c4_2021.json` | QAA2017-03, A522C4, `2021-08-01T00:00:00Z`, `2022-08-01T00:00:00Z` | Golden fixture. 366 days, 20 ground temperature sensors (0.1 to 20 m, no 3 m sensor), plus battery voltage and logger temperature (`relative_z` 0.5). `end` is inclusive, so the last day, 2022-08-01, is partial (count 1: the 00:00 value). |
| `gios2023-07_a5444c_2023a.json` | GIOS2023-07, A5444C, `2023-08-01T00:00:00Z`, `2023-10-31T23:59:59Z` | First of two consecutive chunks of an incomplete year: data from 2023-09-19; the sensors at 4 to 40 m only until 2023-10-08. |
| `gios2023-07_a5444c_2023b.json` | GIOS2023-07, A5444C, `2023-11-01T00:00:00Z`, `2024-01-31T23:59:59Z` | Second chunk: only the 7 sensors at 0.1 to 3 m (the API leaves out columns without data), so the two chunks have different columns. |
| `kan-obo-b_1968.json` | KAN-OBO-B, NoSerial-KAN-OBO-B, `1968-08-01T00:00:00Z`, `1968-09-30T23:59:59Z` | Two months of an old record (one reading a day, 12 sensors 0.25 to 4 m, plus snow columns above the surface), for the "Full record" tests: the record only exists 1967-1970, so the default period has no data. |
| `qaa2017-03_a522c4_raw_2021-08.json` | `/api/v2/measurements/raw`: QAA2017-03, A522C4, `2021-08-01T00:00:00Z`, `2021-08-31T23:59:59Z` (recorded 2026-11-14) | One month of full-resolution data: 744 hourly timestamps, 22 columns (the 20 ground temperature sensors plus battery voltage and logger temperature). `values` is a list of arrays, one per column, aligned with `time`, rounded to 3 decimals. |
| `kan-obo-b_raw_1968.json` | `/api/v2/measurements/raw`: KAN-OBO-B, NoSerial-KAN-OBO-B, `1968-08-01T00:00:00Z`, `1968-09-30T23:59:59Z` (recorded 2026-11-14) | The window of `kan-obo-b_1968.json`, raw: 61 timestamps (one reading a day), 14 columns. |
| `metadata.json` | `GET /api/v1/metadata` of the **production** API (data02), downloaded 2026-12-15 (metadata only, no measurements, no secrets), trimmed by `trim_metadata.py` to the stations below | A trimmed v1 metadata, entries as served (with `installations` and `previous_identifiers`). |
| `metadata_v2.json` | `GET /api/v2/metadata` of the production API, the same download and trim | The same stations, devices, sensors and series (same ids) as `metadata.json`, with `first_measurement_time`/`last_measurement_time` (as of 2026-12-15). The fake API serves it on `/api/v2/metadata`, narrowed by `station`/`serial`/`installation`, and uses it for the measurement requests' selectors and column details. |

The stations of the metadata (`trim_metadata.py`, `STATIONS`; 7 stations, 10 recording
devices, 198 sensors, 193 time series; 61 KB and 80 KB):

- QAA2017-03, KAN-OBO-B: the stations of the recorded payloads, each with one borehole of the
  same identifier.
- GIOS-ITI: the station recorded as GIOS2023-07 on the dev stack on 2026-11-10; in production
  GIOS2023-07 is its borehole installation and an old identifier of the station. The fake API
  serves the GIOS payloads for GIOS-ITI (and `station=GIOS2023-07` reaches it as an alias).
- ILU16013T: two loggers (A521E2, A521E3). KAN2005-01: two loggers, of which only the
  Campbell (34953) has ground temperature sensors below the surface (the Agilent logger has no
  measurements in production either).
- NUKI-SIS-M9: a mast (NUKI-SIS-M9-MAST) and two boreholes (SIS2024-03 until 2026-09-18,
  SIS2026-02 since 2026-09-19), old identifiers SIS2024-03 and NUKI2026-M9 (also an old
  identifier of SIS2026-02), a logger without a serial (deveui feedbeefcafe0001) and the
  Campbell CR300_M9 (12215). No measurement payloads: its tabs load empty data.
- GIOS-SIS: borehole SIS2021-01, which is also an old identifier of the station (the printed
  QR code `?n=sis2021-01`).

All 7 are boreholes by tsp's rules (ground temperature sensors at or below the surface), as
every station of production. The recorded payloads were matched to this metadata (by device
serial, sensor and series name: every column has its sensor; `relative_z` the same); their
columns carry the dev database's ids and no `installation`/`role`, so the fake API gives
them the metadata's.

Locations: the stations and installations carry a `location` (`{"lat", "lon", "elevation",
"position_quality"}` or `null`, the shape monitoring_db's metadata has since PLAN_station-map
T1) with **made-up** coordinates near the sites, not the real positions (`trim_metadata.py`,
`LOCATIONS`, puts them in on every trim). ILU16013T has none; the boreholes SIS2024-03 and
SIS2026-02 have their own, different from their station's; every other installation has its
station's (its effective location, as the API serves it).

Notes on the data:

- QAA2017-03 2021-22 is the year of the owner's pypf poster figure (`plot_trumpets_v3p5.py`,
  `bhole_plot_utils_v1p3.py`). Daily-means mode gives surface (0.1 m) max 15.734 °C and min
  -29.983 °C, ALT 1.966 m, mean at 20 m -8.252 °C, and no zero annual amplitude depth
  (max - min at 20 m is 0.27 °C, so `T: -8.3 °C @ 20.0 m`). Every sensor has 24 values on
  365 days, so the 90 % rule changes nothing in that year.
- The poster shows ALT 1.90 m. The difference is calibration: the poster applies
  `CAL_A522C4.csv` (offsets -0.091 °C at 1.75 m and -0.212 °C at 2.0 m); with those offsets
  the same method gives 1.91 m (checked by hand, 2026-11-10). The dev API serves A522C4
  uncalibrated (`"calibration": null`), and the app never applies calibrations or
  corrections itself. When calibrations are added to monitoring_db, the served values and
  this ALT change; re-record and update the golden test then.
- GIOS2023-07 reads about +16 °C at every depth on the first days (2023-09-19 onward),
  apparently before the string was in the borehole, so its 2023 max curve has no zero
  crossing (ALT n/a). The tests use it as recorded.

Re-record: start the monitoring_db dev stack, run `python tests/tsp/fixtures/record.py`, check
the diff and update this file and the golden values in
`tests/core/unit/test_trumpet.py` (the tests of core/trumpet.py, which read these fixtures too).
The metadata: download `/api/v1/metadata` and `/api/v2/metadata` (read only) and run
`python tests/tsp/fixtures/trim_metadata.py meta_v1.json meta_v2.json` (see its docstring);
then check that the payloads' columns still match (the fake API drops a column without its
sensor in the metadata).

The fake API (`tests/tsp/fake_api.py`) serves these files: `metadata.json` as it is,
`metadata_v2.json` narrowed as the real API, the daily fixtures of a device (`DATA` in
`fake_api.py`) merged and cut to the requested days, and the raw fixtures of a device
(`RAW_DATA`) merged and cut to the requested timestamps (start and end inclusive) on
`/api/v2/measurements/raw`, for every selector of the real API (device, station,
installation, filters; the rules of `tests/nuki/fake_api.py`), the columns with the
metadata's ids, `installation` and `role`. Only the two devices above have raw data; any
other device answers with an empty payload.
