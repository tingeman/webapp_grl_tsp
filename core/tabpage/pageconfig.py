"""The configuration of a tab page (``core.tabpage.PageConfig``, PLAN_tsp-tabs T2): everything
an app's tab page has of its own. ``core.tabpage.create_app(server, client, config)`` builds
the page from it; the cards, tabs, loading, download and comparison are the same code for
every app.

A plain frozen dataclass, no Dash and no HTTP: the app makes one at import time (nuki:
apps/nuki/tabpage.py ``CONFIG``; tsp: apps/tsp/tabpage.py ``make_config``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from core.mdb import download as mdb_download
from core.mdb import texts as mdb_texts

from . import texts


def client_masts(client) -> list:
    """The default ``PageConfig.catalogue``: the client's station list (``Client.masts``)."""
    return client.masts()


def client_mast(client, name):
    """The default ``PageConfig.entry``: one entry with its loggers (``Client.mast``)."""
    return client.mast(name)


def map_token(config) -> str:
    """The map token of a PageConfig (``map_token``, a string or a function giving it),
    stripped; "" without a station header (no map then)."""
    if not config.station_header:
        return ""
    token = config.map_token() if callable(config.map_token) else config.map_token
    return (token or "").strip()


@dataclass(frozen=True)
class PageConfig:
    """What differs between the apps' tab pages.

    url_prefix          the page's URL prefix, with both slashes ("/app/nuki/v3/"); the
                        prefix without its trailing slash redirects to it (301)
    page_title          the browser tab's title (<title>)
    title               the page heading (H1)
    subtitle            the line under the heading
    badge               the badge before the subtitle (None: no badge)
    footer              the footer's text
    noindex             ask search engines not to index the page (robots meta tag)
    banner              (link text, url): the under-construction banner above the controls
                        (texts.BANNER, then a link to the other layout); None: no banner
    catalogue           (client) -> list: the station dropdown's entries, in the shape of
                        ``Client.masts`` ({"name", "station_identifiers", ...}; stored in the
                        ``masts`` store)
    entry               (client, name) -> the entry of that name with its "loggers" (the shape
                        of ``Client.mast``), None when it is no longer there
    preselect_station   the first entry is selected when the page loads (else nothing is
                        selected until the user picks one)
    station_label, station_placeholder   the station dropdown's label and placeholder
    tabs_empty          the tab area's text while no station is chosen
    load_button         a Load button (PLAN_tsp-tabs T3): measurement data waits for Load,
                        which writes the controls into the page's query; the tabs show the
                        query (core/tabpage/callbacks.py). False: the tabs follow the
                        controls at once, and the query follows them (written without a
                        history entry)
    download_budget_s   the download's time budget in seconds, or a function giving it (read
                        at each download); None: DEFAULT_DOWNLOAD_BUDGET_S
    extra_stylesheets, extra_scripts   URLs linked after the page's own (same origin)

    Added for the tsp page (PLAN_tsp-tabs T5; the defaults are nuki's, so nuki's page is
    unchanged):

    default_period      () -> (start, end) dates: the period the controls get for a station
                        or logger (and a link without from/to), computed at each use; the
                        period picker's range is widened to include it. None: the logger's
                        first..last day (nuki)
    footer_links        ((text, url), ...): links after the footer's text (tsp: its previous
                        version)
    stations_unavailable, no_stations   the alert when the station list cannot be loaded
                        ({reason}) or is empty
    loggers_unavailable the alert when a station's loggers cannot be loaded ({reason})
    choose_station      the alert when the chosen station is gone, or the download has none
    download_wording    the download's file name prefix and workbook texts
                        (core.mdb.download.Wording)

    Added for the station header (PLAN_station-map T3, T4; off by default):

    station_header      a header at the top of the tabs' box: the loaded station's name, its
                        coordinates, a site description slot and, with a map token, a satellite
                        map (core/tabpage/cards/header.py)
    map_token           the Dataforsyningen token of the map (DATAFORSYNINGEN_TOKEN), or a
                        function giving it (read when the page is made); "" (or a
                        function giving ""): no map. Rendered into the page, since the
                        browser fetches the map images with it; never logged (repr=False)
    """
    url_prefix: str
    page_title: str
    title: str
    subtitle: str = ""
    badge: str | None = None
    footer: str = ""
    noindex: bool = False
    banner: tuple | None = None
    catalogue: Callable = client_masts
    entry: Callable = client_mast
    preselect_station: bool = True
    station_label: str = mdb_texts.MAST
    station_placeholder: str = mdb_texts.MAST_PLACEHOLDER
    tabs_empty: str = texts.TABS_EMPTY
    load_button: bool = False
    download_budget_s: float | Callable | None = None
    extra_stylesheets: tuple = ()
    extra_scripts: tuple = ()
    default_period: Callable | None = None
    footer_links: tuple = ()
    stations_unavailable: str = mdb_texts.MASTS_UNAVAILABLE
    no_stations: str = mdb_texts.NO_MASTS
    loggers_unavailable: str = mdb_texts.LOGGERS_UNAVAILABLE
    choose_station: str = mdb_texts.CHOOSE_FIRST
    download_wording: mdb_download.Wording = mdb_download.NUKI
    station_header: bool = False
    map_token: str | Callable = field(default="", repr=False)

    def __post_init__(self):
        if not (self.url_prefix.startswith("/") and self.url_prefix.endswith("/")):
            raise ValueError(f"url_prefix must start and end with '/': {self.url_prefix!r}")
