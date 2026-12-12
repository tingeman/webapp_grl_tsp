# Plan: full-resolution time series

## Goal

The time-series plot currently always shows daily means (`/api/v2/measurements/daily`). Add a
**"Daily" on/off switch** for the time series. Off = the measurements at the frequency they were
logged, from `/api/v2/measurements/raw` (monitoring_db `docs/read_api.md`, "GET /api/v2/measurements/raw").
Long ranges are thinned on the server (min/max per time bin) so the browser gets a bounded number
of points; zooming re-fetches the visible window, so a short enough window shows every measurement.
The trumpet plots are unchanged (they stay on daily data).

## Design notes

- **Stateless.** Production runs 2 gunicorn workers, so no per-user data is kept on the server
  between requests. Every raw view (overview or zoom) is one fresh `/raw` request set for a window,
  thinned, sent to the browser. No new dependency (no plotly-resampler).
- **API client.** `Client.raw(params, start, end, now=None) -> RawResult`, built like `daily`
  (chunks, thread pool, timing, ApiError mapping). `_chunk` is parametrised by path and by the
  validation of `values`. Raw chunks are ~5x larger than daily, so the chunk length is its own
  setting `MDB_API_RAW_CHUNK_YEARS` (default 1). Raw requests take datetimes, not only dates
  (zoom windows are sub-day), so the chunker accepts datetimes for `raw`.
- **Parsing.** New module `app/rawseries.py`: `parse_raw(payloads) -> RawData` (times as
  datetime64, keys, depths, values sensors x times, NaN for null) using the **same ground-column
  rule** as `trumpet.parse_daily` (GroundTemperature, relative_z <= 0, first column per depth in
  API order). Factor that rule into one shared helper rather than duplicating it.
- **Thinning** (`rawseries.thin(raw, start, end, max_points=2000)`): per sensor, if the sensor has
  <= `max_points` measurements in the window, return them unchanged (full resolution). Otherwise
  split the window into `max_points // 2` equal time bins and keep, per bin, the min and the max
  measurement at their own timestamps, in time order (spikes survive). Empty bins break the line
  (None point). Lines at full resolution break where the gap between measurements is
  > 10 x the sensor's median interval (and at least 1 hour), so a hole in hourly data is not
  bridged by a straight line. Output: the list-of-dicts shape `figures.timeseries_figure` already
  takes (`key`, `depth`, `dates` -> ISO datetimes, `mean` -> values, `min`/`max` -> None), plus
  per-series `thinned: bool`.
- **Figure.** `timeseries_figure` gets a `resolution` argument (`"daily"` / `"raw"`). Raw mode:
  hover shows value and time (no min/max line), trace `meta` = column key so a zoom Patch can
  match traces. Traces keep the current colours and order. Year band stays shapes[0]/annotations[0]
  (the year Patch relies on it).
- **Resolution label.** A small text element `ts-resolution` under the graph says what is shown:
  "Daily means", "All measurements", or "Thinned: min/max per ~<bin> bin, zoom in for all
  measurements". Never ambiguous.
- **Callbacks.**
  - `load_data` (Load / Full record) takes `State("ts-daily")`. Daily on: as now. Off: the
    trumpets still come from daily; the time series comes from `/raw` for the period, thinned.
    The `data` store also gets the loaded `period` (start, end) so other callbacks can re-fetch.
  - `toggle_resolution` (`Input ts-daily`): if data is loaded, re-fetch the period in the new
    resolution and redraw the time series (with the current year band). No-op without data.
  - `zoom` (`Input ts-graph.relayoutData`, raw mode only): on an x-range change, fetch `/raw`
    for the visible window (clipped to the loaded period), thin, and Patch the traces' x/y by
    `meta` key plus the label. On autorange/reset: back to the period overview. Daily mode and
    y-only zooms: `no_update`, no request. `uirevision` keeps the zoom.
  - All API failures end as the existing alert + one log line, as now.
- **Fake API / fixtures.** `tests/fake_api.py` gets a `/api/v2/measurements/raw` handler (same
  param validation and error envelope as daily, cut by `start`/`end` timestamps). Raw fixtures are
  recorded from the local dev API with `tests/fixtures/record.py` (extended for raw): a short
  QAA2017-03 window (about one month) and the old 1967-1970 record window used by the daily fixtures.

## Assumptions

- Default switch position: **on (Daily)**, so the page behaves as today until the user flips it.
- `max_points` 2000 per sensor (about 1000 bins) for the plot; a module constant, not a setting.
- `MDB_API_RAW_CHUNK_YEARS` default 1 (one year of QAA raw took 2.9 s on dev; the API timeout is 20 s).
- Values are calibrated (API default), as for daily.
- Masked values are not included (API default), as for daily.
- The full-record raw overview fetches everything once on load (QAA: 50k timestamps x 22 columns,
  0.6 MB gzipped, 5 s on dev). Very dense long records may be slow; accepted for now (see Out of scope).
- The switch only affects the time series; the trumpet "Daily means / Daily extremes" toggle is unrelated.
- Plan files live in this repo (`docs/plan/`), which has no other docs yet.

## Tasks

### T1 - API client `raw`, setting, fake API `/raw`, raw fixtures (implementer)
- Files: `app/api_client.py`, `app/config.py`, `webapp_grl_tsp.env.example`, `tests/fake_api.py`,
  `tests/unit/support.py`, `tests/fixtures/record.py`, `tests/fixtures/README.md`, new raw fixture
  files, `tests/unit/test_api_client.py`, `tests/unit/test_config.py`.
- Do: `RawResult`, `Client.raw` (datetime-capable chunking with `raw_chunk_years`), shared `_chunk`
  by path, `MDB_API_RAW_CHUNK_YEARS` setting (validated like `chunk_years`), fake `/raw` handler,
  `requests_to(server, "raw")`, record the raw fixtures from `http://localhost:8099` (local dev only).
- Tests: raw requests cover start..end without gaps/overlap and respect `raw_chunk_years`; sub-day
  windows give one request with exact datetimes; params (station/serial, calibrated default) are
  forwarded; payloads come back in time order; timeout / API error envelope / invalid JSON / missing
  `values` / `values` not a list of arrays -> ApiError with the right text; config default and
  invalid values of the new setting; fake `/raw` cuts by timestamp and rejects unknown params.
- Accept: unit suite green; daily behaviour unchanged.

### T2 - Raw parsing and thinning (implementer)
- Files: new `app/rawseries.py`, `app/trumpet.py` (shared ground-column helper only),
  new `tests/unit/test_rawseries.py`.
- Do: `parse_raw`, `thin` as in the design notes.
- Tests: ground-column selection identical to daily (shared helper; same fixture gives same keys
  and depths); nulls -> gaps; chunks concatenated in order; window with <= max_points gives every
  measurement unchanged and `thinned=False`; dense window gives <= max_points points and
  `thinned=True`; a single-sample spike inside a bin survives thinning (min and max kept); empty
  bins and long gaps produce None breaks; a short gap in regular data does not; all-null sensor
  gives an empty series without error; values rounded like daily (3 decimals); a 10-year hourly
  synthetic dataset for 20 sensors thins in under 1 s.

### T3 - Figure, switch, callbacks (implementer)
- Files: `app/figures.py`, `app/layout.py`, `app/texts.py`, `app/callbacks.py`,
  `tests/unit/test_callbacks.py` (and `tests/dash_page.py` only if Patch/relayout driving needs it).
- Do: `dbc.Switch` id `ts-daily` ("Daily", default on) next to the time series, `ts-resolution`
  label, figure `resolution` argument, `load_data` state + period in store, `toggle_resolution`,
  `zoom` callback, as in the design notes.
- Tests: switch on + Load requests only daily (unchanged figure); switch off + Load requests daily
  and raw, draws raw traces with the same keys/colours order, label says thinned or all;
  toggling with data re-fetches the stored period in the new resolution, keeps the year band;
  toggling without data does nothing; zoom in raw mode requests raw only for the window
  (assert start/end) and patches traces by key; autorange returns to the overview; zoom in daily
  mode and y-only relayout make no request; year slider Patch still moves the band in raw mode;
  an API error on zoom shows the alert and leaves the figure.
- Accept: full `tests/run.sh` (unit, image, smoke) green with `APP_SRC=app`.

### T4 - Docs and smoke check (simple-task)
- Files: `README.md` (feature, new setting), `tests/smoke_check.py` (one raw-mode load against the
  fake API, if the smoke layer can drive it).
- Tests: smoke check passes.

## Out of scope

- Any change to the monitoring_db API, or pagination/streaming of `/raw`.
- Caching raw data on the server, plotly-resampler, WebGL traces.
- Raw data in the trumpet plots or tables; CSV download.
- Release / deployment: new image tag and the `MDB_API_RAW_CHUNK_YEARS` entry in
  `dtu_sus_web_server` are done by the user (the default works without it).
