"""The tab page (installation tabs, modular plot cards): nuki's v3 page framework, shared by the
apps (PLAN_tsp-tabs T2; built in docs/archive/PLAN_v3-layout_COMPLETE.md as apps/nuki/v3/).
An app makes its page with ``create_app(server, client, config)``; everything the app has of
its own is in ``config`` (``PageConfig``, pageconfig.py): prefix, texts, banner, the station
list. nuki's v3 page at /app/nuki/v3/ is ``tabpage.create_app`` (apps/nuki/tabpage.py), tsp's
page at /app/tsp/ ``tabpage.create_app`` (apps/tsp/tabpage.py).

``create_app`` makes one Dash app on the given Flask server, with its own prefix, layout and
callbacks, so its component ids never clash with another Dash app's on that server (nuki's
v2 page). Callbacks are registered with ``app.callback`` on this instance only, never with
the global ``dash.callback`` (Dash copies global callbacks into the first app that sets
itself up). The client is the app's ``core.mdb.api_client.Client`` (one metadata cache and
one parallel cap per process, shared with the app's other pages).

Routing: Dash adds the rules <prefix>, <prefix>_dash-* and <prefix><path:path>. Werkzeug
ranks rules with more static parts first, so these win over a catch-all of a Dash app on a
shorter prefix (nuki: v2's /app/nuki/<path:path>). The prefix without its slash would match
only such a catch-all; a Flask rule redirects it (``add_slash_redirect``).

Static files, all same-origin under the page's prefix:

- core/tabpage/assets/ (v3.css: the tabs and the cards) is this Dash app's assets folder,
  served by Dash under <prefix>assets/ (Dash links every .css and .js in it);
- the base files in core/assets/ (Bootstrap 5.3.8, vendored once; the page style style.css;
  profile.js: the profile card's clientside drawing ``dash_clientside.nuki.profile`` and the
  day slider's tooltip ``dccFunctions.nukiDay``), which nuki's v2 page also serves (its assets
  folder, /app/nuki/assets/), are served by a Flask route under <prefix>base/<name>
  (``add_base_route``; BASE_FILES only) and linked as external stylesheets and script with
  Dash's ?m=<mtime> cache buster, before v3.css;
- the station map's files (PageConfig.station_header with a map token, PLAN_station-map T4):
  Leaflet, proj4 and proj4leaflet (core/assets/vendor/, as find_artek vendors them) and
  stationmap.js (core/assets/), also base files under <prefix>base/, linked only on a page
  with a map. The map images come from api.dataforsyningen.dk (the browser fetches them with
  the token: the one third-party server, and only with a token);
- plotly.js and the Dash renderer come from the installed packages (serve_locally).

Page layout: the controls (station, logger, period, Daily / Full), below them one tab per
installation of the station (tabs.py maps the installation kind to its cards), a "Recording
devices" tab (device picker, health sensors, sensors without an installation), and the station
download below the tabs. The time series cards have a "Compare with..." picker
(cards/compare.py) that adds a linked row of other series of the station.

Package structure: plots/ (pure figure builders, no data access), cards/ (one module per card;
cards/data.py loads a tab's data once for all its cards, cards/compare.py the comparison),
tabs.py (kind -> cards), layout.py (ids), callbacks.py (data flow; the Load button and the
page's query as the loaded state, PLAN_tsp-tabs T3), query.py (the query string: parse, build),
texts.py (wording), pageconfig.py (PageConfig). Nothing here imports an app's code (apps/, config, v2, v3).
"""
from __future__ import annotations

from pathlib import Path

from dash import Dash
from flask import abort, redirect, send_from_directory

from core.mdb import api_client

from . import callbacks, layout, texts  # noqa: F401  (texts: core.tabpage.texts)
from .pageconfig import PageConfig, map_token

__all__ = ["PageConfig", "create_app", "add_slash_redirect", "add_base_route", "BASE_FILES"]

ASSETS = Path(__file__).resolve().parent / "assets"                 # v3.css (Dash assets folder)
BASE_ASSETS = Path(__file__).resolve().parent.parent / "assets"     # core/assets/
BASE_STYLESHEETS = ("bootstrap.min.css", "style.css")
BASE_SCRIPTS = ("profile.js",)
# the station map (PageConfig.station_header with a map token, PLAN_station-map T4): Leaflet
# 1.9.4, proj4 2.22.0 and proj4leaflet 1.0.2 as vendored by find_artek (core/assets/vendor/,
# unchanged, with their licences), then the page's map script; linked only on a page with a map
LEAFLET = "vendor/leaflet-1.9.4/"
MAP_STYLESHEETS = (LEAFLET + "leaflet.css",)
MAP_SCRIPTS = (LEAFLET + "leaflet.js", "vendor/proj4-2.22.0/proj4.js",
               "vendor/proj4leaflet-1.0.2/proj4leaflet.js", "stationmap.js")
MAP_IMAGES = tuple(LEAFLET + "images/" + n for n in ("layers.png", "layers-2x.png", "marker-icon.png",
                                                       "marker-icon-2x.png", "marker-shadow.png"))
BASE_FILES = BASE_STYLESHEETS + BASE_SCRIPTS + MAP_STYLESHEETS + MAP_SCRIPTS + MAP_IMAGES
BASE_PATH = "base/"         # under the page's prefix


def _endpoint(kind: str, url_prefix: str) -> str:
    return f"tabpage_{kind}_" + (url_prefix.strip("/").replace("/", "_") or "root")


def base_url(url_prefix: str, name: str) -> str:
    """The URL of a base file under the page's prefix, with Dash's ?m= cache buster (the
    file's modification time)."""
    return f"{url_prefix}{BASE_PATH}{name}?m={int((BASE_ASSETS / name).stat().st_mtime)}"


def add_base_route(server, url_prefix: str):
    """Serve the base files (BASE_FILES from core/assets/) under <prefix>base/<name>; 404 for
    any other name."""
    def base_file(name):
        if name not in BASE_FILES:
            abort(404)
        return send_from_directory(BASE_ASSETS, name)

    server.add_url_rule(url_prefix + BASE_PATH + "<path:name>", _endpoint("base", url_prefix), base_file)


def add_slash_redirect(server, url_prefix: str):
    """<prefix without its slash> -> 301 <prefix> (without it, a Dash app on a shorter prefix
    would serve its own page there)."""
    server.add_url_rule(url_prefix.rstrip("/"), _endpoint("noslash", url_prefix),
                        lambda: redirect(url_prefix, 301))


def create_app(server, client: api_client.Client, config: PageConfig) -> Dash:
    """The tab page's Dash app on the given Flask server, under ``config.url_prefix``, with the
    API client ``client``."""
    prefix = config.url_prefix
    meta_tags = [{"name": "viewport", "content": "width=device-width, initial-scale=1"}]
    if config.noindex:      # e.g. under construction: keep it out of search engines
        meta_tags.append({"name": "robots", "content": "noindex, nofollow"})
    with_map = bool(map_token(config))
    stylesheets = BASE_STYLESHEETS + (MAP_STYLESHEETS if with_map else ())
    scripts = BASE_SCRIPTS + (MAP_SCRIPTS if with_map else ())
    dash_app = Dash(
        __name__,
        server=server,
        title=config.page_title,
        update_title=None,
        requests_pathname_prefix=prefix,
        routes_pathname_prefix=prefix,
        assets_folder=str(ASSETS),
        external_stylesheets=[base_url(prefix, n) for n in stylesheets] + list(config.extra_stylesheets),
        external_scripts=[base_url(prefix, n) for n in scripts] + list(config.extra_scripts),
        serve_locally=True,
        meta_tags=meta_tags,
    )
    add_slash_redirect(server, prefix)
    add_base_route(server, prefix)
    dash_app.layout = layout.build(config)
    callbacks.register(dash_app, client, config)
    return dash_app
