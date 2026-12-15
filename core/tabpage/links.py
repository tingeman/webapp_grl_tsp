"""Links into the tab page (PLAN_tsp-tabs T4, "Resolving `st`, `in` and `n`"): plain
functions, no Dash and no HTTP.

A link names what to show with the page's query (core/tabpage/query.py):

- ``in=X``: the installation X; its station is selected and X's tab opened. With ``st`` as
  well and another station: ``in`` wins, with a note (texts.LINK_MISMATCH). An unknown ``in``
  with a known ``st``: the station, with a note (texts.LINK_NOT_FOUND).
- ``st=X``: the station X (its first enabled tab, or the tab of a valid ``in``).
- ``n=X``, only when neither ``st`` nor ``in`` is given (the printed QR codes' legacy form,
  ``permafrost.dtu.dk/sqr?n=<borehole>``, which arrives in lower case): first a station X,
  with the tab of its installation X when it has one; else an installation X, as ``in=X``.
- Not in the metadata: texts.LINK_NOT_FOUND and nothing selected. In the metadata but not in
  the page's station list (``entries``, the station dropdown's entries): texts.LINK_NOT_ON_PAGE
  and nothing selected.

All matching ignores case and accepts old identifiers (``previous_identifiers`` of stations
and installations); a current identifier wins over an old one, as the API resolves them
(dtu_sus_monitoring_db docs/read_api.md, "Station aliases", "Selecting an installation").
The result carries the current identifiers, so the address bar then shows the clean form
(``?n=qaa2017-03`` -> ``?st=QAA2017-03&...&in=QAA2017-03``; ``n`` is never written).

The metadata is the v1 metadata the page already has (``Client.metadata_v1()``, cached: the
station list is made from it), so resolving a link makes no request of its own. Without it
(None) only the stations of ``entries`` are known, and no installations.

A dropdown entry has one or more stations (``station_identifiers``; nuki: a mast, one station
each today; tsp: one station each): ``query.entry_for`` finds the entry of a station.
"""
from __future__ import annotations

from . import query, texts

N = query.N


def _key(value) -> str:
    return str(value).strip().casefold()


def _idents(item) -> list:
    """The current identifier of a station or installation, then its old ones."""
    out = [item.get("identifier")] + list(item.get("previous_identifiers") or [])
    return [x for x in out if x]


class Index:
    """The stations and installations of the v1 metadata (and of ``entries``), by identifier
    (case folded, old identifiers too; current ones win)."""

    def __init__(self, meta, entries=()):
        stations = (meta or {}).get("stations") or []
        self.stations: dict = {}            # key -> current station identifier
        self.installations: dict = {}       # key -> (installation identifier, station identifier)
        self.by_station: dict = {}          # station identifier -> {key: installation identifier}
        for current in (True, False):       # current identifiers first: they win
            for s in stations:
                ident = s.get("identifier")
                if not ident:
                    continue
                names = _idents(s)
                for name in names[:1] if current else names[1:]:
                    self.stations.setdefault(_key(name), ident)
                own = self.by_station.setdefault(ident, {})
                for inst in s.get("installations") or []:
                    inst_names = _idents(inst)
                    if not inst_names:
                        continue
                    for name in inst_names[:1] if current else inst_names[1:]:
                        self.installations.setdefault(_key(name), (inst_names[0], ident))
                        own.setdefault(_key(name), inst_names[0])
        for e in entries or []:             # stations of the page the metadata may not list
            for ident in e.get("station_identifiers") or []:
                self.stations.setdefault(_key(ident), ident)

    def station(self, name) -> str | None:
        """The current identifier of the station ``name`` (or an old identifier of it)."""
        return self.stations.get(_key(name)) if name else None

    def installation(self, name):
        """(installation identifier, station identifier) of the installation ``name``, or None."""
        return self.installations.get(_key(name)) if name else None

    def installation_of(self, station, name) -> str | None:
        """The current identifier of the installation ``name`` of ``station``, or None."""
        return self.by_station.get(station, {}).get(_key(name)) if name else None


def is_link(q) -> bool:
    """A parsed query that names something to show (``st``, ``in`` or ``n``)."""
    q = q or {}
    return bool(q.get(query.ST) or q.get(query.IN) or q.get(N))


def resolve(q, entries, meta):
    """(query, note) of a parsed query ``q`` (query.parse): the query with ``st`` (and ``in``)
    the current identifiers and ``n`` dropped, or without ``st`` and ``in`` when the link
    selects nothing; the note (a text of texts, or None) says why. A query that is no link
    (``is_link``) comes back as it is, with no note."""
    q = dict(q or {})
    n = q.pop(N, None)
    st, inst = q.pop(query.ST, None), q.pop(query.IN, None)
    if not (st or inst or n):
        return q, None
    idx = Index(meta, entries)
    note = None
    tab = None
    if inst:
        found = idx.installation(inst)
        if found is not None:
            tab, station = found
            asked = inst
            if st and idx.station(st) != station:
                note = texts.LINK_MISMATCH.format(installation=tab, station=station, asked=st)
        elif st:
            note = texts.LINK_NOT_FOUND.format(name=inst)
            asked, station = st, idx.station(st)
        else:
            return q, texts.LINK_NOT_FOUND.format(name=inst)
    elif st:
        asked, station = st, idx.station(st)
    else:
        asked, station = n, idx.station(n)
        if station is not None:
            tab = idx.installation_of(station, n)
        else:
            found = idx.installation(n)
            if found is not None:
                tab, station = found
    if station is None:
        return q, texts.LINK_NOT_FOUND.format(name=asked)
    entry = query.entry_for(entries, station)
    if entry is None:
        return q, texts.LINK_NOT_ON_PAGE.format(name=asked)
    q[query.ST] = query.station_of(entry)
    if tab is not None:
        q[query.IN] = tab
    return q, note
