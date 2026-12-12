"""The page's callbacks (registered on one Dash app by ``register``).

Data flow:

1. Page load (``url``): the borehole list from /api/v1/metadata (cached by the client) into
   the ``stations`` store and the borehole dropdown.
2. Borehole -> logger dropdown (preselected if the borehole has one logger).
3. "Load" or "Full record": one server callback requests /api/v2/measurements/daily (in
   chunks), computes the time series and the trumpets of every year in both modes
   (core/trumpet.py), draws the time series and puts the trumpets into the ``data`` store
   (``{"station", "device", "trumpets": trumpet.all_trumpets(...)}``). "Full record" also
   sets the period to TSP_EARLIEST..today. The time series is not stored: it only lives in
   its figure, so it is neither sent twice nor sent back to the server on every slider move.
   With the "Daily" switch (``ts-daily``) off the time series comes from /raw instead
   (rawseries.py: thinned to min/max per time bin when dense); the trumpets always come from
   the daily data. The store also holds ``params`` (the API parameters of the logger),
   ``period`` (ISO start, end) and ``load_id`` (the figure's uirevision: a new load resets
   the zoom, a redraw of the same load does not). The ``ts-view`` store holds the trace key
   order and the zoomed x window, so the callbacks never need the (large) figure back.
4. Year slider, mode toggle or a new ``data`` store: the trumpet, its table and the year band
   of the time series (a Patch) are redrawn from the store, with no API request.
5. Switch ``ts-daily`` with data loaded: the time series is fetched again for the stored
   period (or, raw and zoomed, for the visible window) in the other resolution.
6. Zoom (``ts-graph.relayoutData``): the x window goes into ``ts-view``; in raw mode also
   /raw for that window, thinned, patched into the traces by position (key order in
   ``ts-view``); autorange goes back to the period. Daily mode makes no request.
   Nothing is kept on the server between requests.
7. In the browser: the time from a click until the trumpet is drawn (``timing-total``).

Problems end up as a message on the page and one log line, never as a traceback on the page.
"""
from __future__ import annotations

import datetime as dt
import logging
import time
import uuid

import dash_bootstrap_components as dbc
from dash import Input, Output, Patch, State, ctx, html, no_update

import api_client
import figures
import layout
import rawseries
import texts
from core import trumpet

logger = logging.getLogger("tsp")

MAX_YEAR_LABELS = 12
RAW_MAX_POINTS = rawseries.MAX_POINTS      # per sensor and view (a module constant, patched in tests)


# ---- helpers (plain functions, no Dash state) --------------------------------------------

def _alert(text: str, color: str):
    return dbc.Alert(text, color=color, className="tsp-alert mb-3", dismissable=False)


def _size(n: int) -> str:
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _date(value) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def year_marks(trumpets: dict) -> dict:
    """Slider marks for every year with data: labels thinned to at most MAX_YEAR_LABELS,
    incomplete years (daily means) greyed."""
    years = trumpets["years"]
    step = max(1, -(-len(years) // MAX_YEAR_LABELS))
    marks = {}
    for i, y in enumerate(years):
        complete = trumpets["means"][str(y)]["complete"]
        show = i % step == 0 or i == len(years) - 1
        label = str(y) if show else ""
        style = {} if complete else {"color": "#adb5bd", "fontStyle": "italic"}
        marks[str(y)] = {"label": label, "style": style}
    return marks


def bin_text(seconds: float) -> str:
    """A bin width as people say it: '30 s', '15 min', '6 h', '2 d'."""
    if round(seconds) < 60:
        return f"{max(round(seconds), 1)} s"
    if round(seconds / 60) < 60:
        return f"{round(seconds / 60)} min"
    if round(seconds / 3600) < 48:
        return f"{round(seconds / 3600)} h"
    return f"{round(seconds / 86400)} d"


def resolution_text(thinned: rawseries.Thinned | None) -> str:
    """The label under the time series: daily means (None), all measurements or thinned."""
    if thinned is None:
        return texts.TS_RES_DAILY
    if thinned.bin_seconds is None:
        return texts.TS_RES_ALL
    return texts.TS_RES_THINNED.format(bin=bin_text(thinned.bin_seconds))


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def period_bounds(period) -> tuple[dt.datetime, dt.datetime]:
    """(first instant, last instant) of the stored period [start day, end day] in UTC; the
    end is not later than now."""
    start, end = (dt.date.fromisoformat(d) for d in period)
    lo = dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc)
    hi = (dt.datetime(end.year, end.month, end.day, tzinfo=dt.timezone.utc)
          + dt.timedelta(days=1) - dt.timedelta(seconds=1))
    return lo, min(hi, _utc_now().replace(microsecond=0))


def parse_time(value) -> dt.datetime | None:
    """A Plotly axis value ('2021-08-03 12:34:56.789'; ISO with T or Z also) as UTC."""
    if not isinstance(value, str):
        return None
    text = value.strip().replace(" ", "T").removesuffix("Z")
    text, _, frac = text.partition(".")
    try:
        t = dt.datetime.fromisoformat(text + ("." + frac[:6].ljust(6, "0") if frac else ""))
    except ValueError:
        return None
    return t.replace(tzinfo=dt.timezone.utc) if t.tzinfo is None else t.astimezone(dt.timezone.utc)


def zoom_target(relayout):
    """What a relayoutData asks for: "overview" (x autorange), (lo, hi) datetimes of a new x
    range, or None (anything else: autosize, y axis only, ...)."""
    if not isinstance(relayout, dict):
        return None
    if relayout.get("xaxis.autorange") is True:
        return "overview"
    if "xaxis.range[0]" in relayout and "xaxis.range[1]" in relayout:
        pair = [relayout["xaxis.range[0]"], relayout["xaxis.range[1]"]]
    else:
        pair = relayout.get("xaxis.range")
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        return None
    lo, hi = parse_time(pair[0]), parse_time(pair[1])
    if lo is None or hi is None:
        return None
    return (lo, hi) if lo <= hi else (hi, lo)


def clip_window(window, period):
    """The window cut to the stored period (whole seconds), or None if nothing is left."""
    p_lo, p_hi = period_bounds(period)
    lo, hi = max(window[0], p_lo), min(window[1], p_hi)
    return (lo.replace(microsecond=0), hi.replace(microsecond=0)) if lo < hi else None


def raw_view(client: api_client.Client, params: dict, lo: dt.datetime, hi: dt.datetime):
    """(RawResult, Thinned) of the window lo..hi: one /raw request set, thinned to the window."""
    result = client.raw(params, lo, hi)
    thinned = rawseries.thin(rawseries.parse_raw(result.payloads), lo, hi, RAW_MAX_POINTS)
    return result, thinned


def combined_timing(*results) -> api_client.DailyResult:
    """The requests of several results as one, for the timing panel."""
    return api_client.DailyResult(
        payloads=[], requests=[r for x in results for r in x.requests],
        wall_seconds=sum(x.wall_seconds for x in results))


def ts_figure(data: dict, daily: bool, year, client: api_client.Client, window=None):
    """(figure, label, keys) of the time series of a loaded record in one resolution:
    fetches the stored period (raw: ``window`` if given); ``window`` (lo, hi) is also set as the
    x range of the figure, daily or raw; keys = the trace order. Raises
    api_client.ApiError."""
    start, end = (dt.date.fromisoformat(d) for d in data["period"])
    if daily:
        result = client.daily(data["params"], start, end)
        series = trumpet.timeseries(trumpet.parse_daily(result.payloads))
        thinned = None
    else:
        lo, hi = window or period_bounds(data["period"])
        _, thinned = raw_view(client, data["params"], lo, hi)
        series = thinned.series
    fig = figures.timeseries_figure(
        series, data["station"], data["device"], int(year) if year is not None else None,
        "daily" if daily else "raw", data["load_id"],
        [t.strftime("%Y-%m-%d %H:%M:%S") for t in window] if window else None)
    return fig, (resolution_text(thinned) if series else ""), [s["key"] for s in series]


def view_store(keys, resolution, window=None) -> dict:
    """The ``ts-view`` store: the trace key order, the resolution drawn ("daily" or "raw")
    and the x window the user has zoomed to (ISO [lo, hi] or None = the whole period), so no
    callback needs the figure or the switch."""
    return {"keys": list(keys), "resolution": resolution,
            "window": [t.isoformat() for t in window] if window else None}


def timing_items(result: api_client.DailyResult | None, days: int, sensors: int,
                 processing: float):
    """The server's part of the timing panel."""
    stat = lambda label, value: html.Div(  # noqa: E731
        [html.Div(label, className="tsp-stat-label"), html.Div(value, className="tsp-stat-value")],
        className="tsp-stat")
    if result is None:
        return [stat(texts.TIMING_API_WALL, texts.TIMING_NONE)]
    items = [
        stat(texts.TIMING_API_WALL, f"{result.wall_seconds:.2f} s"),
        stat(texts.TIMING_API_SUM, f"{result.request_seconds:.2f} s"),
        stat(texts.TIMING_REQUESTS, str(len(result.requests))),
        stat(texts.TIMING_DAYS, str(days)),
        stat(texts.TIMING_SENSORS, str(sensors)),
        stat(texts.TIMING_PAYLOAD, _size(result.bytes)),
        stat(texts.TIMING_PROCESSING, f"{processing:.2f} s"),
    ]
    details = html.Details([
        html.Summary(texts.TIMING_DETAILS),
        html.Ul([html.Li(texts.TIMING_REQUEST_LINE.format(
            start=r.start, end=r.end, seconds=r.seconds, size=_size(r.bytes)))
            for r in result.requests], className="tsp-requests"),
    ], className="tsp-details")
    return items + [details]


def trumpet_table(t: dict | None, mode: str):
    if not t or not t["depths"]:
        return html.Div(texts.TABLE_EMPTY, className="text-muted small")
    mode_name = texts.MODE_EXTREMES if mode == "extremes" else texts.MODE_MEANS
    fmt = lambda v: "" if v is None else f"{v:.2f}"  # noqa: E731
    head = html.Thead(html.Tr([html.Th(h) for h in (
        texts.TABLE_DEPTH, texts.TABLE_MAX, texts.TABLE_MIN, texts.TABLE_MEAN, texts.TABLE_DAYS)]))
    body = html.Tbody([
        html.Tr([html.Td(f"{d:g}"), html.Td(fmt(mx)), html.Td(fmt(mn)), html.Td(fmt(me)),
                 html.Td(str(n))])
        for d, mx, mn, me, n in zip(t["depths"], t["max"], t["min"], t["mean"], t["valid_days"])])
    return html.Div([
        html.Div(texts.TABLE_TITLE.format(period=t["period"], mode=mode_name),
                 className="tsp-card-title"),
        dbc.Table([head, body], size="sm", striped=True, hover=True, className="tsp-table mb-0"),
    ])


def year_label(t: dict | None):
    if not t:
        return ""
    text = texts.YEAR_SELECTED.format(period=t["period"].replace("-", "–"))
    if not t["complete"]:
        cov = figures.coverage_text(t)
        return [html.Strong(text), html.Span(" · " + texts.YEAR_INCOMPLETE.format(coverage=cov),
                                             className="text-muted")]
    return html.Strong(text)


def load(client: api_client.Client, settings, station, device, start, end, full: bool,
         day: dt.date, daily_mode: bool = True):
    """Everything a click on Load / Full record produces, as a dict of plain values:
    data (store or None), figure, message (alert), timing, period (start, end), year,
    resolution (label under the time series). ``daily_mode`` False: time series from /raw."""
    if full:
        start, end = settings.tsp_earliest, day
    else:
        start, end = _date(start), _date(end)
    period = (start.isoformat() if start else None, end.isoformat() if end else None)
    out = {"data": None, "figure": figures.empty_figure(texts.TS_EMPTY), "message": None,
           "timing": timing_items(None, 0, 0, 0), "period": period, "year": None,
           "trumpets": None, "resolution": "", "keys": []}
    if not station or not device:
        out["message"] = _alert(texts.CHOOSE_FIRST, "warning")
        return out
    if start is None or end is None:
        out["message"] = _alert(texts.CHOOSE_PERIOD, "warning")
        return out
    end = min(end, day)
    if start > end:
        out["message"] = _alert(texts.PERIOD_REVERSED, "warning")
        return out
    name = api_client.device_name(device)
    try:
        params = api_client.device_params(station, device)
    except ValueError:
        out["message"] = _alert(texts.CHOOSE_FIRST, "warning")
        return out
    try:
        result = client.daily(params, start, end)
    except api_client.ApiError as e:
        out["message"] = _alert(str(e), "danger")
        return out

    t0 = time.perf_counter()
    daily = trumpet.parse_daily(result.payloads)
    series = trumpet.timeseries(daily)
    trumpets = trumpet.all_trumpets(daily)
    year = trumpets["default_year"]
    processing = time.perf_counter() - t0
    n_days, n_sensors = int((daily.count > 0).any(axis=0).sum()), len(series)
    logger.info("load %s %s %s..%s: %d request(s), API %.2f s (requests %.2f s), %d bytes, "
                "%d days, %d sensors, %d years, processing %.2f s",
                station, name, start, end, len(result.requests), result.wall_seconds,
                result.request_seconds, result.bytes, n_days, n_sensors,
                len(trumpets["years"]), processing)
    out["timing"] = timing_items(result, n_days, n_sensors, processing)
    if not trumpets["years"]:
        msg = (texts.NO_DATA_FULL.format(station=station, device=name) if full else
               texts.NO_DATA.format(station=station, device=name, start=start, end=end,
                                    earliest=settings.tsp_earliest.isoformat()))
        out["message"] = _alert(msg, "info")
        return out
    load_id = uuid.uuid4().hex[:8]
    if daily_mode:
        out["figure"] = figures.timeseries_figure(series, station, name, year, revision=load_id)
        out["resolution"] = texts.TS_RES_DAILY
        out["keys"] = [s["key"] for s in series]
    else:
        lo, hi = period_bounds((start.isoformat(), end.isoformat()))
        try:
            raw_result, thinned = raw_view(client, params, lo, hi)
        except api_client.ApiError as e:
            out["message"] = _alert(str(e), "danger")
            return out
        out["timing"] = timing_items(combined_timing(result, raw_result), n_days, n_sensors,
                                     processing)
        logger.info("load %s %s raw: %d request(s), API %.2f s, %d bytes, %s",
                    station, name, len(raw_result.requests), raw_result.wall_seconds,
                    raw_result.bytes, resolution_text(thinned))
        out["figure"] = figures.timeseries_figure(thinned.series, station, name, year, "raw",
                                                  load_id)
        out["resolution"] = resolution_text(thinned) if thinned.series else ""
        out["keys"] = [s["key"] for s in thinned.series]
    out["data"] = {"station": station, "device": name, "trumpets": trumpets, "params": params,
                   "period": [start.isoformat(), end.isoformat()], "load_id": load_id}
    out["trumpets"] = trumpets
    out["year"] = year
    out["message"] = _alert(texts.LOADED.format(station=station, device=name, start=start,
                                                end=end, years=len(trumpets["years"])), "success")
    return out


# ---- registration --------------------------------------------------------------------------

def register(app, client: api_client.Client, settings):

    @app.callback(
        Output("stations", "data"),
        Output("station", "options"),
        Output("stations-message", "children"),
        Input("url", "pathname"),
    )
    def fill_stations(_pathname):
        try:
            boreholes = api_client.stations(client.metadata())
        except api_client.ApiError as e:
            return None, [], _alert(texts.STATIONS_UNAVAILABLE.format(reason=str(e)), "danger")
        if not boreholes:
            return [], [], _alert(texts.NO_STATIONS, "warning")
        return (boreholes, [{"label": s["label"], "value": s["identifier"]} for s in boreholes],
                None)

    @app.callback(
        Output("device", "options"),
        Output("device", "value"),
        Input("station", "value"),
        State("stations", "data"),
        prevent_initial_call=True,
    )
    def fill_devices(station, boreholes):
        for s in boreholes or []:
            if s["identifier"] == station:
                devices = s["devices"]
                return devices, devices[0]["value"] if len(devices) == 1 else None
        return [], None

    @app.callback(
        Output("data", "data"),
        Output("ts-graph", "figure"),
        Output("year", "min"),
        Output("year", "max"),
        Output("year", "marks"),
        Output("year", "value"),
        Output("year", "disabled"),
        Output("message", "children"),
        Output("timing-server", "children"),
        Output("period", "start_date"),
        Output("period", "end_date"),
        Output("ts-resolution", "children"),
        Output("ts-view", "data"),
        Input("load", "n_clicks"),
        Input("full", "n_clicks"),
        State("station", "value"),
        State("device", "value"),
        State("period", "start_date"),
        State("period", "end_date"),
        State("ts-daily", "value"),
        running=[(Output("load", "disabled"), True, False),
                 (Output("full", "disabled"), True, False),
                 (Output("ts-daily", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def load_data(_load, _full, station, device, start, end, daily):
        full = ctx.triggered_id == "full"
        try:
            r = load(client, settings, station, device, start, end, full, layout.today(),
                     daily is not False)
        except Exception:   # a bug or an unexpected payload: message, log, page stays usable
            logger.exception("load %s %s failed", station, device)
            return (None, figures.empty_figure(texts.TS_EMPTY), 0, 1, {}, None, True,
                    _alert(texts.UNEXPECTED, "danger"), timing_items(None, 0, 0, 0),
                    no_update, no_update, "", None)
        t = r["trumpets"]
        if t is None:
            slider = (0, 1, {}, None, True)
        else:
            slider = (t["years"][0], t["years"][-1], year_marks(t), r["year"], False)
        start_out, end_out = r["period"] if full else (no_update, no_update)
        return (r["data"], r["figure"], *slider, r["message"], r["timing"], start_out, end_out,
                r["resolution"],
                view_store(r["keys"], "daily" if daily is not False else "raw"))

    def _redraw(data, daily, year, window=None):
        """(figure, label, message, keys) outputs of a redraw of the time series; on an API
        error the alert, and the figure is left as it is."""
        try:
            fig, label, keys = ts_figure(data, daily, year, client, window)
        except api_client.ApiError as e:     # the client logged it
            return no_update, no_update, _alert(str(e), "danger"), no_update
        except Exception:
            logger.exception("time series redraw failed")
            return no_update, no_update, _alert(texts.UNEXPECTED, "danger"), no_update
        return fig, label, no_update, keys

    ts_outputs = (Output("ts-graph", "figure", allow_duplicate=True),
                  Output("ts-resolution", "children", allow_duplicate=True),
                  Output("message", "children", allow_duplicate=True),
                  Output("ts-view", "data", allow_duplicate=True))
    nothing = (no_update, no_update, no_update, no_update)

    @app.callback(
        *ts_outputs,
        Output("ts-daily", "value", allow_duplicate=True),
        Input("ts-daily", "value"),
        State("data", "data"),
        State("ts-view", "data"),
        State("year", "value"),
        prevent_initial_call=True,
    )
    def toggle_resolution(daily, data, view, year):
        if not data or not data.get("period") or not view:
            return (*nothing, no_update)
        daily = daily is not False
        drawn = view.get("resolution")
        if ("daily" if daily else "raw") == drawn:   # already drawn (also the reset below)
            return (*nothing, no_update)
        zoomed = view.get("window")              # the new figure gets the window explicitly
        window = None
        if zoomed:                               # both resolutions: the zoomed window
            lo, hi = (parse_time(t) for t in zoomed)
            window = clip_window((lo, hi), data["period"]) if lo and hi else None
        fig, label, message, keys = _redraw(data, daily, year, window)
        if keys is no_update:       # failed: the switch goes back to what is drawn
            return fig, label, message, no_update, drawn != "raw"
        return (fig, label, message,
                {"keys": keys, "resolution": "daily" if daily else "raw", "window": [t.isoformat() for t in window] if window else None},
                no_update)

    @app.callback(
        *ts_outputs,
        Input("ts-graph", "relayoutData"),
        State("data", "data"),
        State("ts-view", "data"),
        running=[(Output("ts-daily", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def zoom(relayout, data, view):
        if not data or not data.get("period") or not view:
            return nothing
        target = zoom_target(relayout)
        if target is None:
            return nothing
        if target == "overview":
            window = None
        else:
            window = clip_window(target, data["period"])
            if window is None:
                return nothing
        stored = view_store(view["keys"], view.get("resolution"), window)
        if view.get("resolution") != "raw":      # daily: only remember the window, no request
            return no_update, no_update, no_update, stored
        try:
            _, thinned = raw_view(client, data["params"],
                                  *(window or period_bounds(data["period"])))
            by_key = {s["key"]: s for s in thinned.series}
            patch = Patch()
            for i, key in enumerate(view["keys"]):
                s = by_key.get(key)
                patch["data"][i]["x"] = s["dates"] if s else []
                patch["data"][i]["y"] = s["mean"] if s else []
                patch["data"][i]["mode"] = figures.raw_mode(s) if s else "lines"
        except api_client.ApiError as e:     # the client logged it
            return no_update, no_update, _alert(str(e), "danger"), no_update
        except Exception:
            logger.exception("zoom redraw failed")
            return no_update, no_update, _alert(texts.UNEXPECTED, "danger"), no_update
        return patch, resolution_text(thinned), no_update, stored

    @app.callback(
        Output("trumpet-graph", "figure"),
        Output("trumpet-table", "children"),
        Output("year-label", "children"),
        Output("ts-graph", "figure", allow_duplicate=True),
        Input("year", "value"),
        Input("mode", "value"),
        Input("data", "data"),
        State("ts-view", "data"),
        prevent_initial_call=True,
    )
    def draw_year(year, mode, data, view):
        mode = mode if mode in trumpet.MODES else "means"
        if not data or year is None:
            return (figures.empty_figure(texts.TR_EMPTY, figures.TR_HEIGHT),
                    trumpet_table(None, mode), "", no_update)
        try:
            trumpets = data["trumpets"]
            t = trumpets[mode].get(str(year))
            fig = figures.trumpet_figure(t, data["station"], trumpets["x_range"][mode],
                                         trumpets["depth_max"])
            band = no_update      # an empty time series figure has no band (its annotation
            if (view or {}).get("keys"):    # is the "no data" text): leave it alone
                band = Patch()
                shape, label = figures.year_band(int(year) if t else None)
                band["layout"]["shapes"][0] = shape
                band["layout"]["annotations"][0] = label
            return fig, trumpet_table(t, mode), year_label(t), band
        except Exception:
            logger.exception("drawing year %s (%s) failed", year, mode)
            return (figures.empty_figure(texts.UNEXPECTED, figures.TR_HEIGHT),
                    trumpet_table(None, mode), "", no_update)

    # Browser-side timing, in two callbacks: the renderer holds back a callback whose input
    # is downstream of a running one, so one callback on both the click and the figure would
    # only run once, at the end. (1) A click stores performance.now() in t0 at once. (2) The
    # next trumpet figure (the last thing a load draws) shows the time since then, two
    # animation frames after the figure arrived (Plotly has drawn by then), and clears t0.
    app.clientside_callback(
        """
        function(nLoad, nFull) { return [performance.now(), '…']; }
        """,
        Output("t0", "data"),
        Output("timing-total", "children", allow_duplicate=True),
        Input("load", "n_clicks"),
        Input("full", "n_clicks"),
        prevent_initial_call=True,
    )
    app.clientside_callback(
        """
        function(figure, t0) {
            const NU = window.dash_clientside.no_update;
            if (!t0) { return [NU, NU]; }
            return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(
                () => resolve([((performance.now() - t0) / 1000).toFixed(2) + ' s', null]))));
        }
        """,
        Output("timing-total", "children"),
        Output("t0", "data", allow_duplicate=True),
        Input("trumpet-graph", "figure"),
        State("t0", "data"),
        prevent_initial_call=True,
    )
