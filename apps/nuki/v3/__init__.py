"""nuki's v3 page (installation tabs, modular plot cards), under construction, at /app/nuki/v3/:
see docs/archive/PLAN_v3-layout_COMPLETE.md. Since PLAN_tsp-tabs T2 the page is the shared tab
page (core/tabpage/, ``core.tabpage.create_app``); this package holds only nuki's configuration
of it (``CONFIG``, a ``core.tabpage.PageConfig``) and the ``create_app`` that app.py calls.

``app.py`` calls ``create_app(server, client)`` once, after ``v2.create_app``, on the same Flask
server and with the same api_client.Client (one metadata cache and one parallel cap per
process). Routing, static files and the page layout: core/tabpage/__init__.py. The prefix
/app/nuki/v3/ lies under the v2 app's /app/nuki/; the tab page's rules win over v2's catch-all,
and /app/nuki/v3 (no slash) redirects to /app/nuki/v3/. nginx's ``location /app/nuki/``
(dtu_sus_web_server) covers the subpath: no deployment change.
"""
from __future__ import annotations

from dash import Dash

import core.tabpage
from core.mdb import api_client
from v2 import texts as v2_texts

URL_PREFIX = "/app/nuki/v3/"
V2_URL = "/app/nuki/"           # the v2 page, linked from the banner

PAGE_TITLE = "Nukissiorfiit masts (new layout, under construction)"
BADGE = "Under construction"
BANNER_LINK = "Try the V2 layout."


def map_token() -> str:
    """DATAFORSYNINGEN_TOKEN of the settings (the station map; "": no map), read once when the
    page is made."""
    import config       # apps/nuki/config.py (top-level module); reads the env file at import
    return config.settings.dataforsyningen_token


def download_budget_s() -> float:
    """DOWNLOAD_TIME_BUDGET_S of the settings, read at each download (as on the v2 page)."""
    import config       # apps/nuki/config.py (top-level module); reads the env file at import
    return config.settings.download_time_budget_s


CONFIG = core.tabpage.PageConfig(
    url_prefix=URL_PREFIX,
    page_title=PAGE_TITLE,
    title=v2_texts.TITLE,
    subtitle=v2_texts.SUBTITLE,
    badge=BADGE,
    footer=v2_texts.FOOTER,
    noindex=True,               # under construction: out of search engines until it replaces v2
    banner=(BANNER_LINK, V2_URL),
    catalogue=core.tabpage.pageconfig.client_masts,     # the masts (Client.masts)
    entry=core.tabpage.pageconfig.client_mast,          # a mast with its loggers (Client.mast)
    preselect_station=True,     # the first mast, as on the v2 page
    station_label=v2_texts.MAST,
    station_placeholder=v2_texts.MAST_PLACEHOLDER,
    download_budget_s=download_budget_s,
    station_header=True,        # the loaded station's name, coordinates and map (PLAN_station-map)
    map_token=map_token,
)


def create_app(server, client: api_client.Client | None = None) -> Dash:
    """The v3 Dash app on the given Flask server, under URL_PREFIX. ``client``: the API client
    (default: one from config.settings; app.py passes v2's)."""
    if client is None:
        import config       # apps/nuki/config.py (top-level module); reads the env file at import
        client = api_client.Client(**config.client_args(config.settings))
    return core.tabpage.create_app(server, client, CONFIG)
