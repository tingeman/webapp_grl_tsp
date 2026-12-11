"""GRL TSP (thermal state of permafrost): the Dash app, served under /app/tsp/.

gunicorn runs it as app:server (working directory /app, modules of app/ imported as
top-level modules). ``create_app(settings)`` builds one app (the tests build their own,
pointed at a fake API); this module builds the production one from the environment.

The settings come from the environment (config.py, webapp_grl_tsp.env.example). If one is
missing or invalid, the error is logged in one line and the process stops with exit code 4.
The production command uses gunicorn --preload, so this happens in the gunicorn master
before any worker starts: the container stops, never becomes healthy and never serves a
broken page (without --preload, gunicorn's "App failed to load" does the same, but logs a
traceback of its own when several workers fail at once).

Nothing here opens a connection or starts a thread (--preload forks after the import): the
API client creates its thread pool per load and fetches the metadata on first use.

Static files: app/assets/ (Bootstrap 5.3.8 CSS, vendored, and style.css), served by Dash
under /app/tsp/assets/. plotly.js and the Dash renderer come from the installed packages
(serve_locally): the page loads nothing from a third-party server.
"""
import functools
import logging
import sys
from pathlib import Path

from dash import Dash
from flask import Flask

import api_client
import callbacks
import config
import layout
import texts

URL_PREFIX = "/app/tsp/"
ASSETS = Path(__file__).resolve().parent / "assets"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("tsp")


def create_app(settings, client=None) -> Dash:
    """The Dash app for these settings (and API client, default one from the settings)."""
    client = client or api_client.Client.from_settings(settings)
    dash_app = Dash(
        __name__,
        server=Flask(__name__),
        title=texts.TITLE,
        update_title=None,
        requests_pathname_prefix=URL_PREFIX,
        routes_pathname_prefix=URL_PREFIX,
        assets_folder=str(ASSETS),
        serve_locally=True,
        meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"},
                   {"name": "description", "content": texts.SUBTITLE}],
    )
    dash_app.layout = functools.partial(layout.build, settings)
    callbacks.register(dash_app, client, settings)
    return dash_app


try:
    settings = config.load()
except config.ConfigError as e:
    logger.critical("Configuration error: %s. Check the container environment "
                    "(see webapp_grl_tsp.env.example). The app does not start.", e)
    sys.exit(4)

app = create_app(settings)
server = app.server

logger.info("app.py loaded (monitoring_db API: %s, chunks of %d years, %d in parallel, "
            "timeout %g s)", settings.mdb_api_base_url, settings.mdb_api_chunk_years,
            settings.mdb_api_max_parallel, settings.mdb_api_timeout_s)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8050, debug=True)
