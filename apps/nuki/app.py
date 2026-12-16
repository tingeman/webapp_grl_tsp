"""Entry point of webapp_nuki (``gunicorn app:server``): the Flask server, the Dash page
(apps/nuki/v2/) mounted on it at /app/nuki/, and the v3 page under construction (the shared tab
page core/tabpage/ with nuki's configuration, apps/nuki/tabpage.py) at /app/nuki/v3/. Both pages share one API client (one metadata cache and one parallel cap per
process).

The settings come only from the environment (config.py on core/settings.py,
webapp_nuki.env.example); LOG_LEVEL sets the level of the root logger. If one is missing or
invalid, or an old variable name is set, the error is logged in one line ("Configuration
error: ...", no traceback) and the process exits with code 3, gunicorn's worker boot error:
the gunicorn master then stops, so the container stops and never becomes healthy. (No
--preload for nuki: the client and the pages would be made before the fork.)
"""
import logging
import os
import sys

from flask import Flask

import config

logging.basicConfig(level=logging.INFO, force=True)
logger = logging.getLogger(__name__)

try:
    settings = config.settings      # config.load() on first use
except config.ConfigError as e:
    logger.critical("Configuration error: %s. Check the container environment "
                    "(see webapp_nuki.env.example). The app does not start.", e)
    sys.exit(3)

logging.getLogger().setLevel(settings.log_level)     # LOG_LEVEL (default INFO)

logger.info("app.py loaded")
logger.info(f"DASH_ASYNC_SUPPORT: {os.environ.get('DASH_ASYNC_SUPPORT', 'Not set!')}")

server = Flask(__name__)

import v2  # noqa: E402
import tabpage  # noqa: E402
from core.mdb import api_client  # noqa: E402

client = api_client.Client(**config.client_args(settings))
v2_app = v2.create_app(server, client=client)
v3_app = tabpage.create_app(server, client=client)     # after v2 (see tabpage.py, "Routing")


if __name__ == "__main__":
    v2_app.run(debug=settings.log_level == "DEBUG")
