"""The page layout. ``build(settings)`` is called by Dash for every page request (a function
layout), so the date picker's "today" and default period are always current. It makes no
API call: the borehole list is filled by a callback after the page has loaded (so the
container's HEALTHCHECK, which requests this page, never depends on the API).

Component ids (used by callbacks.py and the tests):

    url                    page location; its first render fills the borehole list
    new-page               the line with the link to the tab page at /app/tsp/ (new-page-link)
    stations               dcc.Store: the boreholes and loggers (api_client.stations)
    stations-message       problem with the borehole list
    station, device        dropdowns
    period                 DatePickerRange (start_date, end_date)
    load, full             buttons "Load" and "Full record"
    message                result or problem of the last load
    timing-total           time from click to plots drawn (set in the browser)
    timing-server          the other timing figures of the last load
    t0                     dcc.Store: browser time of the last click (clientside)
    data                   dcc.Store: the trumpets of the loaded record (see callbacks.py)
    ts-daily               dbc.Switch: time series as daily means (on) or every measurement (off)
    ts-view                dcc.Store: trace key order and zoomed x window of ts-graph (callbacks.py)
    ts-graph               time series
    ts-resolution          what the time series shows (daily means / all / thinned)
    year, year-label       year slider and the selected year's description
    mode                   "means" / "extremes"
    trumpet-graph          trumpet curve
    trumpet-table          the year's values per depth
"""
from __future__ import annotations

import datetime as dt

import dash_bootstrap_components as dbc
from dash import dcc, html

import figures
import texts

# the tab page (tabs_page.py), linked from this page, the previous version (PLAN_tsp-tabs T5)
NEW_PAGE_URL = "/app/tsp/"


def today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def hydro_year(day: dt.date) -> int:
    return day.year if day.month >= 8 else day.year - 1


def default_period(day: dt.date, years: int) -> tuple[dt.date, dt.date]:
    """The last ``years`` hydrological years up to ``day``: (1 August, day)."""
    return dt.date(hydro_year(day) - years + 1, 8, 1), day


def _field(label: str, control, help_text: str | None = None, **col):
    children = [dbc.Label(label, className="tsp-label"), control]
    if help_text:
        children.append(html.Div(help_text, className="form-text"))
    return dbc.Col(children, **col)


def _stat(label: str, value, value_id: str | None = None):
    value_props = {"id": value_id} if value_id else {}
    return html.Div([html.Div(label, className="tsp-stat-label"),
                     html.Div(value, className="tsp-stat-value", **value_props)],
                    className="tsp-stat")


def controls(settings, day: dt.date):
    start, end = default_period(day, settings.tsp_default_years)
    return dbc.Card(dbc.CardBody(dbc.Row([
        _field(texts.STATION, dcc.Dropdown(id="station", placeholder=texts.STATION_PLACEHOLDER,
                                           options=[], clearable=False),
               xs=12, md=6, xl=3),
        _field(texts.DEVICE, dcc.Dropdown(id="device", placeholder=texts.DEVICE_PLACEHOLDER,
                                          options=[], clearable=False),
               xs=12, md=6, xl=3),
        _field(texts.PERIOD, dcc.DatePickerRange(
            id="period", start_date=start.isoformat(), end_date=end.isoformat(),
            min_date_allowed=settings.tsp_earliest.isoformat(), max_date_allowed=end.isoformat(),
            display_format="YYYY-MM-DD", first_day_of_week=1, clearable=False,
            className="tsp-period"),
            xs=12, md=6, xl=3),
        dbc.Col([
            dbc.Label(" ", className="tsp-label d-none d-md-block"),
            html.Div([
                dbc.Button(texts.LOAD, id="load", color="primary", n_clicks=0,
                           className="tsp-btn"),
                dbc.Button(texts.FULL_RECORD, id="full", color="primary", outline=True,
                           n_clicks=0, className="tsp-btn",
                           title=texts.FULL_RECORD_HELP.format(
                               earliest=settings.tsp_earliest.isoformat())),
            ], className="d-flex gap-2"),
        ], xs=12, md=6, xl=3),
    ], className="g-3 align-items-start")), className="tsp-card mb-3")


def timing_panel():
    return dbc.Card(dbc.CardBody([
        html.Div(texts.TIMING_TITLE, className="tsp-card-title"),
        html.Div([
            _stat(texts.TIMING_TOTAL, texts.TIMING_NONE, "timing-total"),
            html.Div(id="timing-server", className="tsp-stats-contents"),
        ], className="tsp-stats"),
    ]), className="tsp-card mb-3")


def trumpet_section():
    mode = dbc.RadioItems(
        id="mode", value="means",
        options=[{"label": texts.MODE_MEANS, "value": "means"},
                 {"label": texts.MODE_EXTREMES, "value": "extremes"}],
        className="btn-group", inputClassName="btn-check",
        labelClassName="btn btn-outline-primary btn-sm", labelCheckedClassName="active")
    return dbc.Card(dbc.CardBody([
        dbc.Row([
            dbc.Col([
                dbc.Label(texts.YEAR, className="tsp-label"),
                dcc.Slider(id="year", min=0, max=1, step=None, marks={}, value=None,
                           disabled=True, included=False, allow_direct_input=False,
                           updatemode="mouseup"),
                html.Div(id="year-label", className="tsp-year-label"),
            ], xs=12, lg=8),
            dbc.Col([
                dbc.Label(texts.MODE, className="tsp-label"),
                html.Div(mode, title=texts.MODE_HELP),
            ], xs=12, lg=4),
        ], className="g-3 mb-2"),
        dbc.Row([
            dbc.Col(dcc.Loading(dcc.Graph(
                id="trumpet-graph", figure=figures.empty_figure(texts.TR_EMPTY, figures.TR_HEIGHT),
                config={"displaylogo": False, "responsive": True}),
                type="circle", delay_show=400), xs=12, lg=7),
            dbc.Col(html.Div(id="trumpet-table", className="tsp-table-wrap"), xs=12, lg=5),
        ], className="g-3"),
    ]), className="tsp-card mb-3")


def build(settings):
    day = today()
    return html.Div([
        dcc.Location(id="url", refresh=False),
        dcc.Store(id="stations"),
        dcc.Store(id="data"),
        dcc.Store(id="t0"),
        dcc.Store(id="ts-view"),
        html.Header(dbc.Container([
            html.H1(texts.TITLE, className="tsp-title"),
            html.P(texts.SUBTITLE, className="tsp-subtitle"),
        ], fluid="xl"), className="tsp-header"),
        dbc.Container([
            html.P([texts.V1_NEW_NOTE, " ", html.A(texts.V1_NEW_LINK, id="new-page-link", href=NEW_PAGE_URL)],
                   id="new-page", className="text-muted small mb-2"),
            html.Div(id="stations-message"),
            controls(settings, day),
            dcc.Loading(html.Div(id="message"), type="dot", delay_show=200,
                        overlay_style={"visibility": "visible"}),
            timing_panel(),
            dbc.Card(dbc.CardBody([
                html.Div(dbc.Switch(id="ts-daily", label=texts.TS_SWITCH, value=True,
                                    className="mb-0"),
                         title=texts.TS_SWITCH_HELP, className="d-flex justify-content-end"),
                dcc.Loading(dcc.Graph(
                    id="ts-graph", figure=figures.empty_figure(texts.TS_EMPTY),
                    config={"displaylogo": False, "responsive": True}),
                    type="circle", delay_show=400),
                html.Div(id="ts-resolution", className="text-muted small"),
            ]), className="tsp-card mb-3"),
            trumpet_section(),
            html.Footer(texts.FOOTER, className="tsp-footer"),
        ], fluid="xl", className="tsp-main"),
    ])
