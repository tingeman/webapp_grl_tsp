"""Settings of the app, read only from environment variables (documented in
webapp_grl_tsp.env.example), with the shared loader core/settings.py:

    settings = config.load()          # from os.environ; raises ConfigError
    settings = config.load(mapping)   # from any mapping (tests)
    client_args(settings)             # the arguments of the shared API client
                                      # (core.mdb.api_client.Client: the tab page's)

The variables both apps read (MDB_API_*, DATAFORSYNINGEN_TOKEN, LOG_LEVEL) are declared in
core/settings.py; this module adds tsp's own (TSP_*) and its defaults.

A missing or invalid value, or a variable that is no longer read (e.g. MDB_API_CHUNK_YEARS),
raises ConfigError with one message that names every problem. app.py logs that message and
stops the process (no traceback, no half-working page), so a misconfigured container never
becomes healthy and a deploy with `compose up --wait` fails with the reason in the container
log.
"""
import datetime
from dataclasses import dataclass

import core.settings
from core.settings import ConfigError  # noqa: F401  (config.ConfigError for app.py and tests)


@dataclass(frozen=True)
class Settings(core.settings.ApiSettings):
    # tsp's default (nuki: 2)
    mdb_api_max_parallel: int = 4
    # MDB_API_DAILY_CHUNK_YEARS 3 (core's default): measured on the dev API (2026-11-10), see
    # webapp_grl_tsp.env.example. MDB_API_MAX_RETRIES: on the tab page's client only (the v1
    # page's own client does not retry).
    tsp_default_years: int = 10
    tsp_earliest: datetime.date = datetime.date(1960, 8, 1)


# environment variable -> (field, parser); MDB_API_BASE_URL is the only required one
VARIABLES = {
    **core.settings.SHARED,
    "TSP_DEFAULT_YEARS": ("tsp_default_years", core.settings.positive_int),
    "TSP_EARLIEST": ("tsp_earliest", core.settings.date),
}


def load(environ=None) -> Settings:
    """Settings from environ (default os.environ). An empty value counts as not set."""
    return core.settings.load(Settings, VARIABLES, environ)


def client_args(s: Settings) -> dict:
    """The arguments of core.mdb.api_client.Client (the tab page's client, PLAN_tsp-tabs T5)
    from tsp's settings: ``Client(**client_args(settings))``."""
    return dict(base_url=s.mdb_api_base_url, timeout_s=s.mdb_api_timeout_s, max_retries=s.mdb_api_max_retries,
                backoff_factor=s.mdb_api_backoff_s, max_parallel=s.mdb_api_max_parallel,
                daily_chunk_years=s.mdb_api_daily_chunk_years, raw_chunk_years=s.mdb_api_raw_chunk_years,
                base_url_name="MDB_API_BASE_URL", token=s.mdb_api_token)
