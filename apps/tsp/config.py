"""Settings of the app, read from environment variables (documented in
webapp_grl_tsp.env.example).

    settings = config.load()          # from os.environ; raises ConfigError
    settings = config.load(mapping)   # from any mapping (tests)
    client_args(settings)             # the arguments of the shared API client
                                      # (core.mdb.api_client.Client: the tab page's)

A missing or invalid value raises ConfigError with one message that names every problem.
app.py logs that message and stops the process (no traceback, no half-working page), so a
misconfigured container never becomes healthy and a deploy with `compose up --wait` fails
with the reason in the container log.
"""
import datetime
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class ConfigError(Exception):
    """One or more settings are missing or invalid. The message names all of them."""


@dataclass(frozen=True)
class Settings:
    # Root under which /api/v1/metadata and /api/v2/measurements/daily live, without a
    # trailing slash, e.g. http://<data02-host>/mdb
    mdb_api_base_url: str
    mdb_api_timeout_s: float = 30.0
    mdb_api_max_parallel: int = 4
    # 3: measured on the dev API (2026-11-10), see webapp_grl_tsp.env.example
    mdb_api_chunk_years: int = 3
    # raw chunks are about 5 times larger than daily ones: one year of QAA raw took 2.9 s
    mdb_api_raw_chunk_years: int = 1
    # retries of connection errors only (the tab page's client, core.mdb.api_client; a read
    # timeout or an HTTP error is never retried). The v1 page's own client does not retry.
    mdb_api_max_retries: int = 2
    tsp_default_years: int = 10
    tsp_earliest: datetime.date = datetime.date(1960, 8, 1)
    # the station map's Dataforsyningen token (PLAN_station-map T4): rendered into the page (the
    # browser fetches the map images with it); "": no map. Never logged (repr=False)
    dataforsyningen_token: str = field(default="", repr=False)


def _url(value):
    value = value.strip().rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("must be an http(s) URL such as http://<host>/mdb")
    if parts.query or parts.fragment:
        raise ValueError("must not have a query or fragment")
    return value


def _positive_int(value):
    try:
        n = int(value.strip())
    except ValueError:
        raise ValueError("must be a whole number") from None
    if n < 1:
        raise ValueError("must be 1 or more")
    return n


def _non_negative_int(value):
    try:
        n = int(value.strip())
    except ValueError:
        raise ValueError("must be a whole number") from None
    if n < 0:
        raise ValueError("must be 0 or more")
    return n


def _positive_float(value):
    try:
        x = float(value.strip())
    except ValueError:
        raise ValueError("must be a number (seconds)") from None
    if not x > 0:
        raise ValueError("must be more than 0")
    return x


def _date(value):
    try:
        return datetime.date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("must be a date YYYY-MM-DD") from None


def _token(value):
    """A token: any text without spaces (never part of an error message: see ``load``)."""
    value = value.strip()
    if any(c.isspace() for c in value):
        raise ValueError("must not contain spaces")
    return value


SECRET = ("DATAFORSYNINGEN_TOKEN",)     # an error names the variable, never its value


# environment variable -> (field, parser); MDB_API_BASE_URL is the only required one
_FIELDS = {
    "MDB_API_BASE_URL": ("mdb_api_base_url", _url),
    "MDB_API_TIMEOUT_S": ("mdb_api_timeout_s", _positive_float),
    "MDB_API_MAX_PARALLEL": ("mdb_api_max_parallel", _positive_int),
    "MDB_API_CHUNK_YEARS": ("mdb_api_chunk_years", _positive_int),
    "MDB_API_RAW_CHUNK_YEARS": ("mdb_api_raw_chunk_years", _positive_int),
    "MDB_API_MAX_RETRIES": ("mdb_api_max_retries", _non_negative_int),
    "TSP_DEFAULT_YEARS": ("tsp_default_years", _positive_int),
    "TSP_EARLIEST": ("tsp_earliest", _date),
    "DATAFORSYNINGEN_TOKEN": ("dataforsyningen_token", _token),
}
REQUIRED = ("MDB_API_BASE_URL",)


def load(environ=None):
    """Settings from environ (default os.environ). An empty value counts as not set."""
    environ = os.environ if environ is None else environ
    values, problems = {}, []
    for var, (field, parse) in _FIELDS.items():
        raw = environ.get(var, "")
        if not raw.strip():
            if var in REQUIRED:
                problems.append(f"{var} is not set")
            continue
        try:
            values[field] = parse(raw)
        except ValueError as e:
            problems.append(f"{var} {e}" if var in SECRET else f"{var}={raw!r} {e}")
    if problems:
        raise ConfigError("; ".join(problems))
    return Settings(**values)


def client_args(s: Settings) -> dict:
    """The arguments of core.mdb.api_client.Client (the tab page's client, PLAN_tsp-tabs T5)
    from tsp's settings: ``Client(**client_args(settings))``. The backoff between retries is
    the client's default (0.5 s, as nuki's BACKEND_API_BACKOFF_FACTOR default)."""
    return dict(base_url=s.mdb_api_base_url, timeout_s=s.mdb_api_timeout_s, max_retries=s.mdb_api_max_retries,
                max_parallel=s.mdb_api_max_parallel, daily_chunk_years=s.mdb_api_chunk_years,
                raw_chunk_years=s.mdb_api_raw_chunk_years, base_url_name="MDB_API_BASE_URL")
