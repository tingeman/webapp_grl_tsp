"""Layout pieces shared by the pages (core/mdb/layout.py): the controls card (station, logger,
period, Daily/Full), the under-construction banner, the graphs' config and the labelled
field. Moved from nuki's apps/nuki/v2/layout.py in PLAN_tsp-tabs T2, unchanged apart from the
station dropdown's label and placeholder, which ``controls`` takes as arguments (default:
nuki's "Mast" wording).

Component ids: ``mast`` (the station dropdown; the name and the stores' shapes are nuki's,
kept for every page), ``logger``, ``period``, ``resolution``; ``banner``, ``banner-link``.
"""
import dash_bootstrap_components as dbc
from dash import dcc, html

from . import texts

CONFIG = {"displaylogo": False, "responsive": True}


def _field(label: str, control, **col):
    return dbc.Col([dbc.Label(label, className="nuki-label"), control], **col)


def controls(station_label: str = texts.MAST, station_placeholder: str = texts.MAST_PLACEHOLDER):
    """The controls card: the station dropdown (id ``mast``, label ``station_label``,
    placeholder ``station_placeholder``), logger, period and Daily/Full."""
    resolution = dbc.RadioItems(
        id="resolution", value="daily", persistence=True, persistence_type="session",
        options=[{"label": texts.RES_DAILY, "value": "daily"},
                 {"label": texts.RES_FULL, "value": "full"}],
        className="btn-group", inputClassName="btn-check",
        labelClassName="btn btn-outline-primary", labelCheckedClassName="active")
    return dbc.Card(dbc.CardBody(dbc.Row([
        _field(station_label, dcc.Dropdown(id="mast", options=[], placeholder=station_placeholder,
                                           clearable=False), xs=12, md=6, xl=3),
        _field(texts.LOGGER, dcc.Dropdown(id="logger", options=[], placeholder=texts.LOGGER_PLACEHOLDER,
                                          clearable=False), xs=12, md=6, xl=4),
        _field(texts.PERIOD, dcc.DatePickerRange(
            id="period", display_format="YYYY-MM-DD", first_day_of_week=1, clearable=False,
            updatemode="bothdates", className="nuki-period"), xs=12, md=6, xl=3),
        _field(texts.RESOLUTION, html.Div(resolution, title=texts.RESOLUTION_HELP), xs=12, md=6, xl=2),
    ], className="g-3 align-items-start")), className="nuki-card mb-3")


def banner(link_text: str, url: str):
    """The under-construction banner at the top of a page, with a link to the other layout
    (nuki's v2 and v3 pages)."""
    return dbc.Alert([texts.BANNER, " ", html.A(link_text, id="banner-link", href=url)],
                     id="banner", color="warning", className="nuki-alert mb-3")
