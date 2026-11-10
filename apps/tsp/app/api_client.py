"""Client of the monitoring_db read API: metadata (cached) and chunked daily aggregates.

    client = Client(base_url, timeout_s=30, max_parallel=4, chunk_years=3)
    client.metadata()                      -> the /api/v1/metadata JSON (cached 10 min)
    stations(metadata)                     -> boreholes and their loggers, for the selectors
    client.daily(params, start, end)       -> DailyResult (payloads, per-request timing)

Every problem with the API (not reachable, timeout, an HTTP error with the API's JSON error
shape ``{"error": {"code", "message", "details"}}``, an answer that is not the expected JSON)
raises ``ApiError``: ``str(error)`` is a short message for the page (texts.py), and the
client has already logged one WARNING line with the technical reason. No other exception
escapes for API problems.

The client only reads: ``GET <base>/api/v1/metadata`` and ``GET
<base>/api/v2/measurements/daily`` with ``station``/``serial`` (or ``deveui``), ``start`` and
``end``. It sends no ``calibrated`` or ``include_masked`` parameter: the API's defaults apply
(calibrated values, masked values left out), and the app never corrects values itself.

Chunks (``chunks()``): a period is split at 1 August into requests of ``chunk_years``
hydrological years, at most ``max_parallel`` in flight at once. The API's ``start`` and
``end`` are both inclusive on the raw timestamps, so a chunk ends one second before the next
one starts (``...-07-31T23:59:59Z``): no measurement is fetched twice and none is missed. The
last chunk ends at the end of the last day, or now if that is earlier.

Nothing is created at import or in the constructor apart from plain attributes and a lock:
gunicorn imports the app with --preload and then forks, so thread pools and connections are
made per call (one pool per load).
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
import time
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from dataclasses import dataclass

import requests

import texts

logger = logging.getLogger("tsp.api")

METADATA_TTL_S = 600.0
GROUND_TEMPERATURE = "GroundTemperature"
_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class ApiError(Exception):
    """An API problem. str(e) is the message for the page; e.reason the technical cause."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class RequestTiming:
    start: str          # the request's start parameter
    end: str            # the request's end parameter
    seconds: float      # wall time of the request, including reading the body
    bytes: int          # size of the JSON body (after transfer decompression)


@dataclass(frozen=True)
class DailyResult:
    payloads: list          # the /daily JSON of each chunk, in time order
    requests: list          # RequestTiming per chunk, in time order
    wall_seconds: float     # from the first request sent to the last answer read

    @property
    def request_seconds(self) -> float:
        return sum(r.seconds for r in self.requests)

    @property
    def bytes(self) -> int:
        return sum(r.bytes for r in self.requests)


# ---- chunks ---------------------------------------------------------------------------------

def _utc(day: dt.date) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)


def chunks(start: dt.date, end: dt.date, years: int, now: dt.datetime | None = None):
    """(start, end) request parameters covering the days start..end (both inclusive) in
    pieces of ``years`` hydrological years. Consecutive pieces touch without overlap (end =
    next start - 1 s); the last piece ends at the end of ``end`` or ``now``, whichever is
    earlier. Empty if the period lies entirely in the future."""
    if years < 1:
        raise ValueError("years must be 1 or more")
    now = (now or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0)
    first = _utc(start)
    last = min(_utc(end) + dt.timedelta(days=1) - dt.timedelta(seconds=1), now)
    if last < first:
        return []
    hydro_year = start.year if start.month >= 8 else start.year - 1
    out = []
    lo = first
    boundary_year = hydro_year + years
    while lo <= last:
        boundary = dt.datetime(boundary_year, 8, 1, tzinfo=dt.timezone.utc)
        hi = min(boundary - dt.timedelta(seconds=1), last)
        out.append((lo.strftime(_TS_FORMAT), hi.strftime(_TS_FORMAT)))
        lo = boundary
        boundary_year += years
    return out


# ---- metadata -------------------------------------------------------------------------------

def stations(metadata: dict) -> list[dict]:
    """The boreholes for the selectors: stations with at least one logger that has ground
    temperature sensors at or below the surface (a GroundTemperature time series and
    relative_z <= 0). Sorted by identifier:

        [{"identifier", "label", "devices": [{"value", "label"}, ...]}, ...]

    A device's value selects it in the API (``device_params``): ``serial:<serial>``, or
    ``deveui:<deveui>`` for a logger without a serial (the API cannot combine a deveui with
    a station). A logger with neither is left out. Label: ``<serial> — <display name>``.
    Raises ApiError if the metadata does not have the expected shape.
    """
    try:
        ground_sensors = {t["sensor_id"] for t in metadata.get("timeseries") or []
                          if t.get("name") == GROUND_TEMPERATURE}
        device_ids = {s["recording_device_id"] for s in metadata.get("sensors") or []
                      if s["id"] in ground_sensors and s.get("relative_z") is not None
                      and float(s["relative_z"]) <= 0}
        by_station: dict = {}
        for d in metadata.get("recording_devices") or []:
            if d["id"] not in device_ids:
                continue
            serial, deveui = (d.get("serial") or "").strip(), (d.get("deveui") or "").strip()
            if serial:
                value, ident = f"serial:{serial}", serial
            elif deveui:
                value, ident = f"deveui:{deveui}", deveui
            else:
                continue
            name = (d.get("display_name") or "").strip()
            label = f"{ident} — {name}" if name else ident
            by_station.setdefault(d["station_id"], []).append({"value": value, "label": label})
        out = []
        for s in metadata.get("stations") or []:
            devices = by_station.get(s["id"])
            if not devices:
                continue
            ident, name = s["identifier"], (s.get("name") or "").strip()
            label = ident if not name or name == ident else f"{ident} · {name}"
            out.append({"identifier": ident, "label": label,
                        "devices": sorted(devices, key=lambda x: x["label"])})
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.warning("API metadata has an unexpected shape: %s: %s", type(e).__name__, e)
        raise ApiError(texts.API_INVALID, f"metadata shape: {e}") from None
    return sorted(out, key=lambda x: x["identifier"])


def device_params(station: str, device: str) -> dict:
    """Query parameters that select one logger (see ``stations``)."""
    kind, _, ident = (device or "").partition(":")
    if kind == "serial" and ident:
        return {"station": station, "serial": ident}
    if kind == "deveui" and ident:
        return {"deveui": ident}
    raise ValueError(f"not a device value: {device!r}")


def device_name(device: str) -> str:
    """The serial or deveui of a device value, for messages and titles."""
    return (device or "").partition(":")[2]


# ---- client ---------------------------------------------------------------------------------

class Client:
    def __init__(self, base_url: str, timeout_s: float = 30.0, max_parallel: int = 4,
                 chunk_years: int = 3):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.max_parallel = max_parallel
        self.chunk_years = chunk_years
        self._lock = threading.Lock()
        self._metadata = None           # (monotonic time, JSON)

    @classmethod
    def from_settings(cls, settings) -> "Client":
        return cls(settings.mdb_api_base_url, settings.mdb_api_timeout_s,
                   settings.mdb_api_max_parallel, settings.mdb_api_chunk_years)

    def clear_cache(self):
        with self._lock:
            self._metadata = None

    def _get(self, path: str, params: dict | None = None):
        """(JSON, seconds, bytes) of one GET; raises ApiError (not logged here)."""
        url = self.base_url + path
        t0 = time.perf_counter()
        try:
            r = requests.get(url, params=params, timeout=self.timeout_s)
            body = r.content
        except requests.Timeout:
            raise ApiError(texts.API_TIMEOUT.format(seconds=self.timeout_s),
                           f"timeout after {self.timeout_s:g} s") from None
        except requests.RequestException as e:
            raise ApiError(texts.API_UNREACHABLE, f"{type(e).__name__}: {e}") from None
        seconds = time.perf_counter() - t0
        if not 200 <= r.status_code < 300:
            code, message = None, None
            try:
                err = r.json().get("error") or {}
                code, message = err.get("code"), err.get("message")
            except (ValueError, AttributeError):
                pass
            detail = f"{message} ({code}, HTTP {r.status_code})" if message else f"HTTP {r.status_code}"
            raise ApiError(texts.API_ERROR.format(detail=detail),
                           f"HTTP {r.status_code} {code or ''} {message or body[:200]!r}".strip())
        try:
            data = r.json()
        except ValueError:
            raise ApiError(texts.API_INVALID, f"invalid JSON ({len(body)} bytes)") from None
        if not isinstance(data, dict):
            raise ApiError(texts.API_INVALID, f"JSON {type(data).__name__}, not an object")
        return data, seconds, len(body)

    def metadata(self) -> dict:
        """/api/v1/metadata, cached in this process for 10 minutes (failures are not cached)."""
        with self._lock:
            if self._metadata and time.monotonic() - self._metadata[0] < METADATA_TTL_S:
                return self._metadata[1]
        try:
            data, seconds, size = self._get("/api/v1/metadata")
        except ApiError as e:
            logger.warning("API metadata failed: %s (%s/api/v1/metadata)", e.reason, self.base_url)
            raise
        logger.info("API metadata: %d stations, %.2f s, %d bytes",
                    len(data.get("stations") or []), seconds, size)
        with self._lock:
            self._metadata = (time.monotonic(), data)
        return data

    def _chunk(self, params: dict, start: str, end: str):
        data, seconds, size = self._get("/api/v2/measurements/daily",
                                        {**params, "start": start, "end": end})
        if not all(k in data for k in ("time", "columns", "values")):
            raise ApiError(texts.API_INVALID, "daily answer without time/columns/values")
        return data, RequestTiming(start, end, seconds, size)

    def daily(self, params: dict, start: dt.date, end: dt.date,
              now: dt.datetime | None = None) -> DailyResult:
        """The daily aggregates of start..end (dates, inclusive) for one logger (params from
        device_params), in chunks, at most max_parallel at once. Raises ApiError."""
        pieces = chunks(start, end, self.chunk_years, now)
        t0 = time.perf_counter()
        results: list = [None] * len(pieces)
        try:
            if len(pieces) == 1:
                results[0] = self._chunk(params, *pieces[0])
            elif pieces:
                pool = ThreadPoolExecutor(max_workers=min(self.max_parallel, len(pieces)),
                                          thread_name_prefix="mdb-api")
                try:
                    futures = {pool.submit(self._chunk, params, s, e): i
                               for i, (s, e) in enumerate(pieces)}
                    done, _ = wait(futures, return_when=FIRST_EXCEPTION)
                    for f in done:
                        if f.exception() is not None:
                            raise f.exception()
                    for f, i in futures.items():
                        results[i] = f.result()
                finally:
                    # after an error: drop the queued chunks, do not wait for running ones
                    pool.shutdown(wait=False, cancel_futures=True)
        except ApiError as e:
            logger.warning("API daily failed: %s (%s, %s..%s, %d request(s))",
                           e.reason, _describe(params), start, end, len(pieces))
            raise
        wall = time.perf_counter() - t0
        return DailyResult([r[0] for r in results], [r[1] for r in results], wall)


def _describe(params: dict) -> str:
    return " ".join(f"{k}={v}" for k, v in params.items())
