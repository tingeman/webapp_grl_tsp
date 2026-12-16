"""tsp's tab page at /app/tsp/ (PLAN_tsp-tabs T5): the shared tab page (core/tabpage/, nuki's
v3 layout: one tab per installation of the station, a Recording devices tab, the station
download) with tsp's configuration. app.py mounts it on the same Flask server as the previous
version of the page (the package v1/, /app/tsp/v1/).

    config = make_config(settings)          # tsp's core.tabpage.PageConfig
    create_app(server, settings, client=None)   -> the page's Dash app on ``server``

What is tsp's own (``make_config``):

- the Load button (``load_button``): nothing is fetched before Load, a link (``?st=``,
  ``?in=``, ``?n=``) loads at once; no station is selected when the page opens;
- the station list (``catalogue``): tsp's boreholes, by the rules of the v1 page
  (``api_client.stations``: stations with GroundTemperature sensors at or below the surface,
  from the v1 metadata), one entry per station: name = the station identifier, its label as
  on v1 ("<identifier> · <name>" when the name differs) and the station's location; from
  ``client.metadata_v1()`` (cached), the metadata the page's links are resolved with, so a
  link costs no request;
- a station's loggers (``entry``): every logger of the station with measurements, from its
  v2 metadata (``Client.station_entry``, cached; the request the tabs need anyway);
- the period: the last TSP_DEFAULT_YEARS hydrological years (1 August .. today), as v1;
- the station header with its map (``station_header``; the map with DATAFORSYNINGEN_TOKEN);
- texts (v1/texts.py, "the tab page"), the footer's link to the previous version, the
  download's file name prefix "tsp" and workbook title.

The client is ``core.mdb.api_client.Client`` with tsp's settings (``config.client_args``:
MDB_API_*), its own metadata cache and parallel cap; v1 keeps its own client
(v1.api_client.Client). Nothing here opens a connection or starts a thread (gunicorn --preload).
"""
from __future__ import annotations

import datetime as dt

from dash import Dash

import core.tabpage
from core.mdb import api_client as mdb_api
from core.mdb import download as mdb_download
from core.mdb import texts as mdb_texts

import config
from v1 import api_client       # v1's client module: the borehole rules (stations)
from v1 import texts            # tsp's texts; the tab page's at its end

URL_PREFIX = "/app/tsp/"
V1_URL = "/app/tsp/v1/"     # the previous version, linked in the footer
DOWNLOAD_PREFIX = "tsp"


def hydro_year(day: dt.date) -> int:
    return day.year if day.month >= 8 else day.year - 1


def default_period(years: int, day: dt.date | None = None) -> tuple[dt.date, dt.date]:
    """The last ``years`` hydrological years up to ``day`` (default today, UTC): (1 August, day),
    as the v1 page's default period."""
    day = day or dt.datetime.now(dt.timezone.utc).date()
    return dt.date(hydro_year(day) - years + 1, 8, 1), day


def catalogue(client: mdb_api.Client) -> list:
    """The station dropdown's entries: tsp's boreholes (``api_client.stations`` of the cached
    v1 metadata), sorted by identifier:

        [{"name": "<identifier>", "label": "<identifier>[ · <name>]",
          "station_identifiers": ["<identifier>"],
          "location": {"lat", "lon", "elevation", "position_quality"} | None}, ...]

    "location": the station's, from the same metadata (``core.mdb.api_client.location``; None
    if unknown or malformed). Raises core.mdb.api_client.ApiError (the API, or metadata of an
    unexpected shape)."""
    meta = client.metadata_v1()
    try:
        boreholes = api_client.stations(meta)
    except api_client.ApiError as e:        # logged by api_client.stations
        raise mdb_api.ApiError(mdb_texts.API_INVALID, e.reason) from None
    locations = mdb_api.station_locations(meta)
    return [{"name": b["identifier"], "label": b["label"], "station_identifiers": [b["identifier"]],
             "location": locations.get(b["identifier"])}
            for b in boreholes]


def entry(client: mdb_api.Client, name: str) -> dict:
    """The entry ``name`` (a station identifier) with its loggers (``Client.station_entry``)."""
    return client.station_entry(name)


def make_config(settings: config.Settings) -> core.tabpage.PageConfig:
    """tsp's PageConfig for these settings (TSP_DEFAULT_YEARS: the default period)."""
    years = settings.tsp_default_years
    return core.tabpage.PageConfig(
        url_prefix=URL_PREFIX,
        page_title=texts.TABS_PAGE_TITLE,
        title=texts.TITLE,
        subtitle=texts.SUBTITLE,
        badge=None,
        footer=texts.FOOTER,
        footer_links=((texts.TABS_V1_LINK, V1_URL),),
        noindex=True,           # behind basic auth anyway; as nuki's tab page
        banner=None,
        catalogue=catalogue,
        entry=entry,
        preselect_station=False,
        station_label=texts.TABS_STATION,
        station_placeholder=texts.TABS_STATION_PLACEHOLDER,
        tabs_empty=texts.TABS_EMPTY,
        load_button=True,
        default_period=lambda: default_period(years),
        stations_unavailable=texts.TABS_STATIONS_UNAVAILABLE,
        no_stations=texts.TABS_NO_STATIONS,
        loggers_unavailable=texts.TABS_LOGGERS_UNAVAILABLE,
        choose_station=texts.TABS_CHOOSE_STATION,
        download_wording=mdb_download.Wording(prefix=DOWNLOAD_PREFIX, title=texts.TABS_XLSX_TITLE,
                                              station=texts.TABS_XLSX_STATION),
        station_header=True,
        map_token=settings.dataforsyningen_token,     # DATAFORSYNINGEN_TOKEN; "": no map
    )


def create_app(server, settings: config.Settings, client: mdb_api.Client | None = None) -> Dash:
    """The tab page's Dash app on ``server`` under URL_PREFIX; ``client`` default: one from the
    settings (``config.client_args``)."""
    client = client or mdb_api.Client(**config.client_args(settings))
    return core.tabpage.create_app(server, client, make_config(settings))
