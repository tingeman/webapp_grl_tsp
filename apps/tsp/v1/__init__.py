"""tsp's previous page, at /app/tsp/v1/ (the page that was at /app/tsp/ until PLAN_tsp-tabs T5;
unchanged apart from the prefix and a line linking to the tab page). Deleted when v1 is retired.

``app.py`` calls ``create_app(server, settings, client=None)`` once on its Flask server, next to
the tab page (tabpage.py); /app/tsp/v1 (no slash) redirects to /app/tsp/v1/ (301).

The package is imported as ``v1`` (apps/tsp/ is the import root: the working directory of
gunicorn, /app/apps/tsp in the image). Its modules import each other relatively (as nuki's v2
package), so their names cannot collide with top-level modules of apps/tsp/. They may import
top-level modules (texts, stations); nothing outside v1/ except app.py imports v1:

    layout.py      the page layout (a function layout, no API call)
    callbacks.py   the callbacks (registered on this Dash app only)
    figures.py     the time series and trumpet figures
    api_client.py  v1's own monitoring_db API client (API v1 metadata, v2 daily/raw); the
                   borehole rules (``stations``) are the top-level stations.py, shared with
                   the tab page
    rawseries.py   raw series parsing and thinning
    texts.py       v1's texts (title, subtitle and footer from the top-level texts.py)

Static files: v1/assets/ (Bootstrap 5.3.8 CSS, vendored, and style.css), served by Dash under
/app/tsp/v1/assets/. plotly.js and the Dash renderer come from the installed packages
(serve_locally): the page loads nothing from a third-party server.
"""
import functools
from pathlib import Path

from dash import Dash

import core.tabpage

from . import api_client, callbacks, layout, texts

URL_PREFIX = "/app/tsp/v1/"
ASSETS = Path(__file__).resolve().parent / "assets"


def create_app(server, settings, client=None) -> Dash:
    """The previous version of the page on ``server`` under URL_PREFIX, for these settings (and
    API client, default one from the settings); /app/tsp/v1 redirects to it."""
    client = client or api_client.Client.from_settings(settings)
    dash_app = Dash(
        __name__,
        server=server,
        title=texts.V1_PAGE_TITLE,
        update_title=None,
        requests_pathname_prefix=URL_PREFIX,
        routes_pathname_prefix=URL_PREFIX,
        assets_folder=str(ASSETS),
        serve_locally=True,
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"},
                   {"name": "description", "content": texts.SUBTITLE}],
    )
    core.tabpage.add_slash_redirect(server, URL_PREFIX)
    dash_app.layout = functools.partial(layout.build, settings)
    callbacks.register(dash_app, client, settings)
    return dash_app
