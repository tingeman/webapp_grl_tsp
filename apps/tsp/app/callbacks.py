"""The page's callbacks (registered on one Dash app by ``register``).

Data flow:

1. Page load (``url``): the borehole list from /api/v1/metadata (cached by the client) into
   the ``stations`` store and the borehole dropdown.
2. Borehole -> logger dropdown (preselected if the borehole has one logger).
3. "Load" or "Full record": one server callback requests /api/v2/measurements/daily (in
   chunks), computes the time series and the trumpets of every year in both modes
   (trumpet.py), draws the time series and puts the trumpets into the ``data`` store
   (``{"station", "device", "trumpets": trumpet.all_trumpets(...)}``). "Full record" also
   sets the period to TSP_EARLIEST..today. The time series is not stored: it only lives in
   its figure, so it is neither sent twice nor sent back to the server on every slider move.
4. Year slider, mode toggle or a new ``data`` store: the trumpet, its table and the year band
   of the time series (a Patch) are redrawn from the store, with no API request.
5. In the browser: the time from a click until the trumpet is drawn (``timing-total``).

Problems end up as a message on the page and one log line, never as a traceback on the page.
"""
from __future__ import annotations

import datetime as dt
import logging
import time

import dash_bootstrap_components as dbc
from dash import Input, Output, Patch, State, ctx, html, no_update

import api_client
import figures
import layout
import texts
import trumpet

logger = logging.getLogger("tsp")

MAX_YEAR_LABELS = 12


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
         day: dt.date):
    """Everything a click on Load / Full record produces, as a dict of plain values:
    data (store or None), figure, message (alert), timing, period (start, end), year."""
    if full:
        start, end = settings.tsp_earliest, day
    else:
        start, end = _date(start), _date(end)
    period = (start.isoformat() if start else None, end.isoformat() if end else None)
    out = {"data": None, "figure": figures.empty_figure(texts.TS_EMPTY), "message": None,
           "timing": timing_items(None, 0, 0, 0), "period": period, "year": None,
           "trumpets": None}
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
    out["figure"] = figures.timeseries_figure(series, station, name, year)
    out["data"] = {"station": station, "device": name, "trumpets": trumpets}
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
        Input("load", "n_clicks"),
        Input("full", "n_clicks"),
        State("station", "value"),
        State("device", "value"),
        State("period", "start_date"),
        State("period", "end_date"),
        running=[(Output("load", "disabled"), True, False),
                 (Output("full", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def load_data(_load, _full, station, device, start, end):
        full = ctx.triggered_id == "full"
        try:
            r = load(client, settings, station, device, start, end, full, layout.today())
        except Exception:   # a bug or an unexpected payload: message, log, page stays usable
            logger.exception("load %s %s failed", station, device)
            return (None, figures.empty_figure(texts.TS_EMPTY), 0, 1, {}, None, True,
                    _alert(texts.UNEXPECTED, "danger"), timing_items(None, 0, 0, 0),
                    no_update, no_update)
        t = r["trumpets"]
        if t is None:
            slider = (0, 1, {}, None, True)
        else:
            slider = (t["years"][0], t["years"][-1], year_marks(t), r["year"], False)
        start_out, end_out = r["period"] if full else (no_update, no_update)
        return (r["data"], r["figure"], *slider, r["message"], r["timing"], start_out, end_out)

    @app.callback(
        Output("trumpet-graph", "figure"),
        Output("trumpet-table", "children"),
        Output("year-label", "children"),
        Output("ts-graph", "figure", allow_duplicate=True),
        Input("year", "value"),
        Input("mode", "value"),
        Input("data", "data"),
        prevent_initial_call=True,
    )
    def draw_year(year, mode, data):
        mode = mode if mode in trumpet.MODES else "means"
        if not data or year is None:
            return (figures.empty_figure(texts.TR_EMPTY, figures.TR_HEIGHT),
                    trumpet_table(None, mode), "", no_update)
        try:
            trumpets = data["trumpets"]
            t = trumpets[mode].get(str(year))
            fig = figures.trumpet_figure(t, data["station"], trumpets["x_range"][mode],
                                         trumpets["depth_max"])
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
