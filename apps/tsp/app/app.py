"""GRL TSP (thermal state of permafrost): the Dash app, served under /app/tsp/.

gunicorn runs it as app:server (working directory /app, modules of app/ imported as
top-level modules). This is the skeleton: a placeholder page. The layout, callbacks and the
API client come later (PLAN_tsp-app T4 in dtu_sus_web_server).

The settings come from the environment (config.py, webapp_grl_tsp.env.example). If one is
missing or invalid, the error is logged in one line and the process stops with exit code 4.
The production command uses gunicorn --preload, so this happens in the gunicorn master
before any worker starts: the container stops, never becomes healthy and never serves a
broken page (without --preload, gunicorn's "App failed to load" does the same, but logs a
traceback of its own when several workers fail at once).
"""
import logging
import sys

import dash_bootstrap_components as dbc
from dash import Dash, html
from flask import Flask

import config

URL_PREFIX = "/app/tsp/"
TITLE = "Thermal state of permafrost"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("tsp")

try:
    settings = config.load()
except config.ConfigError as e:
    logger.critical("Configuration error: %s. Check the container environment "
                    "(see webapp_grl_tsp.env.example). The app does not start.", e)
    sys.exit(4)

server = Flask(__name__)
app = Dash(
    __name__,
    server=server,
    title=TITLE,
    requests_pathname_prefix=URL_PREFIX,
    routes_pathname_prefix=URL_PREFIX,
)

app.layout = dbc.Container(
    [
        html.H1(TITLE),
        html.P("Borehole ground temperatures in Greenland. Work in progress.", id="placeholder"),
    ],
    fluid=True,
)

logger.info("app.py loaded (monitoring_db API: %s)", settings.mdb_api_base_url)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8050, debug=True)
