"""Settings of the app, read only from environment variables (documented in
webapp_nuki.env.example), with the shared loader core/settings.py (as tsp's config.py):

    settings = config.load()          # from os.environ; raises ConfigError
    settings = config.load(mapping)   # from any mapping (tests)
    config.settings                   # the process's settings: config.load() on first use
    client_args(settings)             # the arguments of core.mdb.api_client.Client

The variables both apps read (MDB_API_*, DATAFORSYNINGEN_TOKEN, LOG_LEVEL) are declared in
core/settings.py; this module adds nuki's own (NUKI_*) and its defaults. No file is read.

``config.settings`` is loaded when first used, not at import (so importing a page module never
fails): app.py uses it first and stops the process on a ConfigError; the pages read it at
request time (the download budget) or when they are made (the map token, a default client).
Tests replace it with ``mock.patch.object(config, "settings", ...)``.
"""
import re
from dataclasses import dataclass

import core.settings
from core.settings import ConfigError  # noqa: F401  (config.ConfigError for app.py and tests)


@dataclass(frozen=True)
class Settings(core.settings.ApiSettings):
    # nuki's default (tsp: 4): most /raw and /daily requests in flight at once per data call
    mdb_api_max_parallel: int = 2
    # Stations whose identifier fully matches this regular expression are shown
    nuki_station_pattern: str = r"^NUKI-SIS-M[0-9]+$"
    # Download: no new API request is started after this many seconds (must stay below nginx's
    # proxy_read_timeout minus MDB_API_TIMEOUT_S and the build time)
    nuki_download_time_budget_s: float = 75.0


def _station_pattern(value):
    value = value.strip()
    try:
        re.compile(value)
    except re.error as exc:
        raise ValueError(f"is not a valid regular expression ({exc})") from None
    return value


# environment variable -> (field, parser); MDB_API_BASE_URL is the only required one
VARIABLES = {
    **core.settings.SHARED,
    "NUKI_STATION_PATTERN": ("nuki_station_pattern", _station_pattern),
    "NUKI_DOWNLOAD_TIME_BUDGET_S": ("nuki_download_time_budget_s", core.settings.positive_float),
}


def load(environ=None) -> Settings:
    """Settings from environ (default os.environ). An empty value counts as not set."""
    return core.settings.load(Settings, VARIABLES, environ)


def __getattr__(name):
    # config.settings: loaded on first use and kept (module attribute from then on)
    if name == "settings":
        globals()["settings"] = value = load()
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def client_args(s: Settings) -> dict:
    """The arguments of core.mdb.api_client.Client from nuki's settings (the client takes plain
    arguments; this maps nuki's setting names to them): ``Client(**client_args(settings))``."""
    return dict(base_url=s.mdb_api_base_url, timeout_s=s.mdb_api_timeout_s,
                max_retries=s.mdb_api_max_retries, backoff_factor=s.mdb_api_backoff_s,
                max_parallel=s.mdb_api_max_parallel, daily_chunk_years=s.mdb_api_daily_chunk_years,
                raw_chunk_years=s.mdb_api_raw_chunk_years, station_pattern=s.nuki_station_pattern,
                base_url_name="MDB_API_BASE_URL", token=s.mdb_api_token)
