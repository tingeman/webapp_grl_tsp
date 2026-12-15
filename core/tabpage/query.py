"""The tab page's query string (PLAN_tsp-tabs T3, "The URL is the loaded state"): plain
functions, no Dash and no HTTP.

What the tabs show is the page's query, not the controls:

    ?st=<station>&logger=<logger value>&from=YYYY-MM-DD&to=YYYY-MM-DD&res=daily|full&in=<installation>

``st`` is the station identifier (``station_of`` an entry of the station dropdown; nuki: the
mast's first station identifier), ``logger`` the logger dropdown's value (a single logger, or
"all:<entry name>"), ``from``/``to`` the period, ``res`` Daily/Full, ``in`` the installation
whose tab is open (none for the Recording devices tab). ``LOAD_KEYS`` are what a Load loads;
``in`` only picks the tab.

- ``parse(search)``: the known parameters of a query string, with a usable value (a valid
  date for ``from``/``to``, ``RESOLUTIONS`` for ``res``); anything else is left out.
- ``build(state)``: the query string of a state (``ORDER``; "" without a station).
- ``same_load(a, b)``: two states that load the same (``LOAD_KEYS``; ``in`` does not count).
- ``station_of(entry)``, ``entry_for(entries, st)``: a dropdown entry's station identifier and
  back (any of the entry's stations, case ignored; old identifiers are resolved before, in
  core/tabpage/links.py, which also reads ``n``).

The callbacks that use them are in core/tabpage/callbacks.py.
"""
from __future__ import annotations

import datetime as dt
from urllib.parse import parse_qsl, quote, urlencode

ST = "st"
IN = "in"
LOGGER = "logger"
FROM = "from"
TO = "to"
RES = "res"
N = "n"             # the printed QR codes' legacy form (core/tabpage/links.py): parsed, never written

LOAD_KEYS = (ST, LOGGER, FROM, TO, RES)     # what a Load loads (the cache key's parts and the station)
ORDER = (ST, LOGGER, FROM, TO, RES, IN)      # the parameters in the order build() writes them
KNOWN = ORDER + (N,)                         # the parameters parse() keeps
RESOLUTIONS = ("daily", "full")
DEFAULT_RES = "daily"
SAFE = ":"          # left as it is in a value ("all:NUKI-SIS-M9", "serial:NUKI-SIS-M9:12215")


def day(value) -> str | None:
    """"YYYY-MM-DD" of a date value ("2024-10-14", "2024-10-14T00:00:00"), None if not a date."""
    if not value:
        return None
    text = str(value)[:10]
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _clean(name: str, value: str):
    value = (value or "").strip()
    if not value:
        return None
    if name in (FROM, TO):
        return day(value) if len(value) == 10 else None
    if name == RES:
        value = value.lower()
        return value if value in RESOLUTIONS else None
    return value


def parse(search) -> dict:
    """{name: value} of the known parameters (``KNOWN``) of a query string ("?st=..." or
    "st=..."; None and "" give {}), each with a usable value; the first of a repeated one.
    ``from`` after ``to``: both are left out (the page's defaults)."""
    out: dict = {}
    for name, value in parse_qsl((search or "").lstrip("?"), keep_blank_values=False):
        if name in KNOWN and name not in out:
            value = _clean(name, value)
            if value is not None:
                out[name] = value
    if FROM in out and TO in out and out[FROM] > out[TO]:
        del out[FROM], out[TO]
    return out


def build(state) -> str:
    """The query string ("?st=...", parameters in ``ORDER``, empty values left out) of a state
    (a dict with the keys of ``ORDER``; others are ignored); "" without a station."""
    state = state or {}
    if not state.get(ST):
        return ""
    pairs = [(name, state[name]) for name in ORDER if state.get(name) not in (None, "")]
    return "?" + urlencode(pairs, safe=SAFE, quote_via=quote)


def load_part(state) -> dict:
    """The ``LOAD_KEYS`` of a state (dates as "YYYY-MM-DD")."""
    state = state or {}
    out = {name: state.get(name) for name in LOAD_KEYS}
    out[FROM], out[TO] = day(out[FROM]), day(out[TO])
    return out


def same_load(a, b) -> bool:
    """Two states that load the same data (``LOAD_KEYS``; ``in`` only picks the tab). None
    is the same as None only."""
    if not a or not b:
        return not a and not b
    return load_part(a) == load_part(b)


def station_of(entry) -> str | None:
    """The station identifier of an entry of the station dropdown (its first
    "station_identifiers"), None without one."""
    idents = (entry or {}).get("station_identifiers") or []
    return idents[0] if idents else None


def entry_for(entries, st) -> dict | None:
    """The entry of the station dropdown with the station ``st`` (one of its
    "station_identifiers", case ignored), else None."""
    if not st:
        return None
    key = str(st).casefold()
    return next((e for e in entries or []
                 if any(str(i).casefold() == key for i in (e or {}).get("station_identifiers") or [])), None)
