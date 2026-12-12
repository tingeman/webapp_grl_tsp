# Test fixtures

Payloads of the monitoring_db read API (`GET /api/v2/measurements/daily` and `/raw`, and the metadata), recorded from the
monitoring_db dev stack (`http://localhost:8099`) on 2026-11-10 with `record.py` in this
folder (a development tool, not used by the tests). They are kept exactly as served, apart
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
| `metadata.json` | `GET /api/v1/metadata?station=<s>` for QAA2017-03, GIOS2023-07, KAN-OBO-B, ILU16013T, KAN2005-01, SIS2024-01, lists merged in that order (`record.py`, `METADATA_STATIONS`) | A trimmed metadata. ILU16013T has two loggers; KAN2005-01 has two loggers of which only one has ground temperature sensors below the surface; SIS2024-01 (a Nukissiorfiit mast) has a logger without a serial (deveui only) and no `GroundTemperature` series, so it is not a borehole. Entries as served. |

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

The fake API (`tests/tsp/fake_api.py`) serves these files: `metadata.json` as it is, the daily
fixtures of a device (`DATA` in `fake_api.py`) merged and cut to the requested days, and the raw
fixtures of a device (`RAW_DATA`) merged and cut to the requested timestamps (start and end
inclusive) on `/api/v2/measurements/raw`. Only the two devices above have raw data; any other
device answers with an empty payload.
