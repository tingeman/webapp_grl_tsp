"""Settings of the apps, read only from environment variables (PLAN_settings-layout T1).

Each app's config.py declares its settings as a frozen dataclass that extends ``ApiSettings``
(the variables both apps read, declared once here) and a table of its variables that extends
``SHARED``, and loads them with ``load``:

    @dataclass(frozen=True)
    class Settings(core.settings.ApiSettings):
        mdb_api_max_parallel: int = 4              # an app's own default of a shared variable
        tsp_default_years: int = 10                # an app's own variable

    VARIABLES = {**core.settings.SHARED, "TSP_DEFAULT_YEARS": ("tsp_default_years", positive_int)}

    core.settings.load(Settings, VARIABLES)        # from os.environ
    core.settings.load(Settings, VARIABLES, env)   # from any mapping (tests)

The table maps VARIABLE -> (field, parser); the default is the dataclass field's default, and
a field without a default is required. A parser takes the raw text and returns the value, or
raises ValueError with a short reason ("must be 1 or more").

``load`` returns the settings or raises ``ConfigError`` with one message that names every
problem: a required variable that is not set, a value a parser rejects, and every variable
that is no longer read (``REMOVED``, e.g. BACKEND_API_BASE_URL), so that a deployment that
forgot to update its env file stops at once with the reason instead of starting with
defaults. An empty value counts as not set. Variables the table does not name are ignored
(e.g. APP, or a stale INFLUXDB_*).

Secret values (the fields declared with ``repr=False``: MDB_API_TOKEN, DATAFORSYNINGEN_TOKEN)
never appear in an error message or in ``repr``, so they never reach a log.
"""
from __future__ import annotations

import dataclasses
import datetime
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class ConfigError(Exception):
    """One or more settings are missing or invalid. The message names all of them."""


# ---- parsers ---------------------------------------------------------------------------------

API_SUFFIXES = ("/api/v1", "/api/v2")


def url(value: str) -> str:
    """An http(s) URL without a trailing "/" and without a trailing /api/v1 or /api/v2 (the
    API root, e.g. http://<host>/mdb; the old nuki form .../mdb/api/v1 is accepted)."""
    value = value.strip().rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("must be an http(s) URL such as http://<host>/mdb")
    if parts.query or parts.fragment:
        raise ValueError("must not have a query or fragment")
    for suffix in API_SUFFIXES:
        if value.endswith(suffix):
            value = value[:-len(suffix)].rstrip("/")
            break
    if not urlsplit(value).netloc:
        raise ValueError("must be an http(s) URL such as http://<host>/mdb")
    return value


def positive_int(value: str) -> int:
    try:
        n = int(value.strip())
    except ValueError:
        raise ValueError("must be a whole number") from None
    if n < 1:
        raise ValueError("must be 1 or more")
    return n


def non_negative_int(value: str) -> int:
    try:
        n = int(value.strip())
    except ValueError:
        raise ValueError("must be a whole number") from None
    if n < 0:
        raise ValueError("must be 0 or more")
    return n


def _number(value: str) -> float:
    try:
        x = float(value.strip())
    except ValueError:
        raise ValueError("must be a number (seconds)") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError("must be a finite number (seconds)")
    return x


def positive_float(value: str) -> float:
    x = _number(value)
    if not x > 0:
        raise ValueError("must be more than 0")
    return x


def non_negative_float(value: str) -> float:
    x = _number(value)
    if x < 0:
        raise ValueError("must be 0 or more")
    return x


def date(value: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("must be a date YYYY-MM-DD") from None


def token(value: str) -> str:
    """A token: any text without spaces. Its value is never part of an error (see ``load``)."""
    value = value.strip()
    if any(c.isspace() for c in value):
        raise ValueError("must not contain spaces")
    return value


LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def log_level(value: str) -> str:
    """One of LOG_LEVELS (any case), returned in upper case."""
    level = value.strip().upper()
    if level not in LOG_LEVELS:
        raise ValueError("must be one of " + ", ".join(LOG_LEVELS))
    return level


# ---- the shared settings ---------------------------------------------------------------------

@dataclass(frozen=True)
class ApiSettings:
    """The settings both apps read. An app extends it (its own fields, and its own defaults by
    declaring a shared field again with another default)."""
    # Root of the monitoring_db API, under which /api/v1/metadata and /api/v2/... live, without
    # a trailing slash, e.g. http://<data02-host>/mdb. Required.
    mdb_api_base_url: str
    # The API token (R27): sent as "Authorization: Bearer <token>". "": no header. Never logged.
    mdb_api_token: str = field(default="", repr=False)
    # Timeout of one API request, in seconds
    mdb_api_timeout_s: float = 30.0
    # Retries of connection errors only (a read timeout or an HTTP error is never retried)
    mdb_api_max_retries: int = 2
    # Backoff factor between those retries, in seconds
    mdb_api_backoff_s: float = 0.5
    # Most API requests in flight at once per data call (the API has 4 workers for all apps);
    # each app sets its own default
    mdb_api_max_parallel: int = 2
    # Years per /daily request (hydrological years, split at 1 August) and per /raw request
    mdb_api_daily_chunk_years: int = 3
    mdb_api_raw_chunk_years: int = 1
    # The station map's Dataforsyningen token (PLAN_station-map): rendered into the page (the
    # browser fetches the map images with it); "": no map. Never logged.
    dataforsyningen_token: str = field(default="", repr=False)
    # Level of the root logger: DEBUG, INFO, WARNING or ERROR
    log_level: str = "INFO"


# environment variable -> (field, parser), for ApiSettings
SHARED = {
    "MDB_API_BASE_URL": ("mdb_api_base_url", url),
    "MDB_API_TOKEN": ("mdb_api_token", token),
    "MDB_API_TIMEOUT_S": ("mdb_api_timeout_s", positive_float),
    "MDB_API_MAX_RETRIES": ("mdb_api_max_retries", non_negative_int),
    "MDB_API_BACKOFF_S": ("mdb_api_backoff_s", non_negative_float),
    "MDB_API_MAX_PARALLEL": ("mdb_api_max_parallel", positive_int),
    "MDB_API_DAILY_CHUNK_YEARS": ("mdb_api_daily_chunk_years", positive_int),
    "MDB_API_RAW_CHUNK_YEARS": ("mdb_api_raw_chunk_years", positive_int),
    "DATAFORSYNINGEN_TOKEN": ("dataforsyningen_token", token),
    "LOG_LEVEL": ("log_level", log_level),
}

# variables that are no longer read -> what to do instead. Set (non-empty) in the environment,
# each is a configuration error (in both apps).
REMOVED = {
    "BACKEND_API_BASE_URL": "use MDB_API_BASE_URL (the root, without /api/v1)",
    "BACKEND_API_TIMEOUT_SECONDS": "use MDB_API_TIMEOUT_S",
    "BACKEND_API_MAX_RETRIES": "use MDB_API_MAX_RETRIES",
    "BACKEND_API_BACKOFF_FACTOR": "use MDB_API_BACKOFF_S",
    "BACKEND_API_MAX_PARALLEL": "use MDB_API_MAX_PARALLEL",
    "BACKEND_API_RAW_CHUNK_YEARS": "use MDB_API_RAW_CHUNK_YEARS",
    "BACKEND_API_DAILY_CHUNK_YEARS": "use MDB_API_DAILY_CHUNK_YEARS",
    "DOWNLOAD_TIME_BUDGET_S": "use NUKI_DOWNLOAD_TIME_BUDGET_S",
    "MDB_API_CHUNK_YEARS": "use MDB_API_DAILY_CHUNK_YEARS",
    "DEBUG": "use LOG_LEVEL=DEBUG (default INFO)",
    "APP_ENV": "no env file is read; pass the settings in the container environment (compose env_file:)",
}


def load(cls, variables: dict, environ=None):
    """An instance of the dataclass ``cls`` from ``environ`` (default os.environ), with the
    table ``variables`` (VARIABLE -> (field, parser)). Raises ConfigError naming every problem;
    the value of a secret variable (its field has repr=False) is never part of the message."""
    environ = os.environ if environ is None else environ
    fields = {f.name: f for f in dataclasses.fields(cls)}
    values, problems = {}, []
    for var, hint in REMOVED.items():
        if environ.get(var, "").strip():
            problems.append(f"{var} is no longer read: {hint}")
    for var, (name, parse) in variables.items():
        f = fields[name]
        raw = environ.get(var, "")
        if not raw.strip():
            if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
                problems.append(f"{var} is not set")
            continue
        try:
            values[name] = parse(raw)
        except ValueError as e:
            problems.append(f"{var} {e}" if not f.repr else f"{var}={raw.strip()!r} {e}")
    if problems:
        raise ConfigError("; ".join(problems))
    return cls(**values)
