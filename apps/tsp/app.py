"""GRL TSP (thermal state of permafrost): one Flask server with two Dash pages (PLAN_tsp-tabs T5):

- /app/tsp/: the tab page (tabs_page.py: the shared tab page core/tabpage/ with tsp's
  configuration; its own API client, core.mdb.api_client);
- /app/tsp/v1/: the previous version of the page (the v1 modules: layout.py, callbacks.py,
  figures.py, api_client.py, ...; unchanged apart from the prefix and a link to the tab
  page); /app/tsp/v1 (no slash) redirects there (301).

gunicorn runs it as app:server (working directory /app/apps/tsp, its modules imported as
top-level modules). ``create_server(settings)`` builds the server with both pages (the tests
build their own, pointed at a fake API); this module builds the production one from the
environment.

Routing: each Dash app adds <prefix>, <prefix>_dash-*, <prefix>assets/... and the catch-all
<prefix><path:path>. Werkzeug ranks rules with more static parts first, so v1's
/app/tsp/v1/... rules win over the tab page's catch-all /app/tsp/<path:path>; /app/tsp/v1
alone would match only that catch-all, so a Flask rule redirects it
(core.tabpage.add_slash_redirect). nginx's ``location /app/tsp/`` (dtu_sus_web_server, basic
auth) covers both pages.

The settings come only from the environment (config.py on core/settings.py,
webapp_grl_tsp.env.example); LOG_LEVEL sets the level of the root logger. If one is missing or
invalid, or an old variable name is set, the error is logged in one line and the process
stops with exit code 4. The production command uses gunicorn --preload, so this happens in the gunicorn master
before any worker starts: the container stops, never becomes healthy and never serves a
broken page (without --preload, gunicorn's "App failed to load" does the same, but logs a
traceback of its own when several workers fail at once).

Nothing here opens a connection or starts a thread (--preload forks after the import): the
API client creates its thread pool per load and fetches the metadata on first use.

Static files: v1: apps/tsp/assets/ (Bootstrap 5.3.8 CSS, vendored, and style.css), served by
Dash under /app/tsp/v1/assets/; the tab page: core/tabpage/__init__.py (under /app/tsp/assets/
and /app/tsp/base/). plotly.js and the Dash renderer come from the installed packages
(serve_locally): the pages load nothing from a third-party server.
"""
import functools
import logging
import sys
from pathlib import Path

from dash import Dash
from flask import Flask

import core.tabpage

import api_client
import callbacks
import config
import layout
import tabs_page
import texts

URL_PREFIX = tabs_page.URL_PREFIX     # "/app/tsp/": the tab page
V1_PREFIX = "/app/tsp/v1/"            # the previous version
ASSETS = Path(__file__).resolve().parent / "assets"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("tsp")


def create_v1(server, settings, client=None) -> Dash:
    """The previous version of the page on ``server`` under V1_PREFIX, for these settings (and
    API client, default one from the settings); /app/tsp/v1 redirects to it."""
    client = client or api_client.Client.from_settings(settings)
    dash_app = Dash(
        __name__,
        server=server,
        title=texts.V1_PAGE_TITLE,
        update_title=None,
        requests_pathname_prefix=V1_PREFIX,
        routes_pathname_prefix=V1_PREFIX,
        assets_folder=str(ASSETS),
        serve_locally=True,
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"},
                   {"name": "description", "content": texts.SUBTITLE}],
    )
    core.tabpage.add_slash_redirect(server, V1_PREFIX)
    dash_app.layout = functools.partial(layout.build, settings)
    callbacks.register(dash_app, client, settings)
    return dash_app


def create_server(settings, client=None, tabs_client=None):
    """(Flask server, v1 Dash app, tab page Dash app) for these settings; ``client`` v1's API
    client (api_client.Client), ``tabs_client`` the tab page's (core.mdb.api_client.Client),
    each by default one from the settings."""
    server = Flask(__name__)
    v1 = create_v1(server, settings, client)
    tabs = tabs_page.create_app(server, settings, tabs_client)
    return server, v1, tabs


try:
    settings = config.load()
except config.ConfigError as e:
    logger.critical("Configuration error: %s. Check the container environment "
                    "(see webapp_grl_tsp.env.example). The app does not start.", e)
    sys.exit(4)

logging.getLogger().setLevel(settings.log_level)     # LOG_LEVEL (default INFO)

server, v1_app, tabs_app = create_server(settings)

logger.info("app.py loaded (monitoring_db API: %s, daily chunks of %d years, %d in parallel, "
            "timeout %g s, %d retries on the tab page; pages %s and %s)", settings.mdb_api_base_url,
            settings.mdb_api_daily_chunk_years, settings.mdb_api_max_parallel, settings.mdb_api_timeout_s,
            settings.mdb_api_max_retries, URL_PREFIX, V1_PREFIX)

if __name__ == "__main__":
    tabs_app.run(host="0.0.0.0", port=8050, debug=True)
