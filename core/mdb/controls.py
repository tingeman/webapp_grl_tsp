"""Plain helpers of the controls, info line, heading, zoom and download callbacks
(core/mdb/controls.py, shared by the apps). Moved from nuki's apps/nuki/v2/callbacks.py in
PLAN_tsp-tabs T1: the helpers the v3 page uses and what they need, unchanged. The callback
registration stays in each page (nuki: apps/nuki/v2/callbacks.py ``register``, which uses
these too, and the tab page, core/tabpage/).

No Dash state: every function takes plain values (the ``masts`` store, a logger value, dates,
a relayoutData dict, an api_client.Client) and returns plain values or Dash components.

- logger values: ``all_value``/``is_all`` ("all:<mast>" = All loggers), ``find_mast``,
  ``find_logger``, ``logger_options``, ``logger_period``;
- the controls' callback bodies: ``mast_list``, ``mast_with_loggers``, ``period_values``;
- periods and windows: ``full_period`` (a Full load's year), ``day_bounds``, ``parse_time``,
  ``zoom_target`` (relayoutData), ``clip_window``, ``zoomed_full``, ``zoom_window``;
- what is shown: ``info_parts`` (the info line), ``heading``, ``_full_what``, ``_daily_what``;
- download: ``download_ticks``, ``download_years``, ``download_file`` (download.export as a
  dcc.Download), ``DOWNLOAD_ALL``, ``XLSX_TYPE``.

Problems end up as an alert (``str(ApiError)``, texts.py), never as a traceback on the page.
"""
from __future__ import annotations

import datetime as dt
import re

import dash_bootstrap_components as dbc
from dash import dcc, html, no_update

from . import api_client, download, figures, texts

UTC = dt.timezone.utc


def _alert(text: str, color: str):
    return dbc.Alert(text, color=color, className="nuki-alert mb-3", dismissable=False)


def size_text(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(n, 0) / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


bin_text = figures.bin_text


def _date(value) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _utc_now() -> dt.datetime:
    return dt.datetime.now(UTC).replace(microsecond=0)


def find_mast(masts, name):
    return next((m for m in masts or [] if m["name"] == name), None)


ALL_PREFIX = "all:"


def all_value(mast_name: str) -> str:
    """The logger dropdown value of "All loggers" of a mast."""
    return ALL_PREFIX + mast_name


def is_all(value) -> bool:
    return isinstance(value, str) and value.startswith(ALL_PREFIX)


def logger_options(mast) -> list:
    """The logger dropdown options of a catalogue mast: its loggers, and "All loggers" last
    when it has 2 or more."""
    loggers = mast.get("loggers") or []
    options = [{"label": lg["label"], "value": lg["value"]} for lg in loggers]
    if len(loggers) >= 2:
        options.append({"label": texts.LOGGER_ALL, "value": all_value(mast["name"])})
    return options


def logger_period(masts, value):
    """(first, last) "YYYY-MM-DD" of a logger value (All loggers: the union of the mast's
    loggers' periods), or None."""
    if is_all(value):
        mast = find_mast(masts, value[len(ALL_PREFIX):])
        loggers = [lg for lg in (mast or {}).get("loggers", []) if lg.get("last")]
        if not loggers:
            return None
        return (min((lg.get("first") or lg["last"])[:10] for lg in loggers),
                max(lg["last"][:10] for lg in loggers))
    lg = find_logger(masts, value)
    if lg is None or not lg.get("last"):
        return None
    return (lg.get("first") or lg["last"])[:10], lg["last"][:10]


def find_logger(masts, value):
    for m in masts or []:
        for lg in m.get("loggers") or []:
            if lg["value"] == value:
                return lg
    return None


def full_period(start: dt.date, end: dt.date):
    """(start, end, limited) of a Full load: the period, or the year up to its end date
    (365 or 366 days: the day after ``end``, one year back), so it is one raw chunk."""
    after = end + dt.timedelta(days=1)
    try:
        lo = after.replace(year=after.year - 1)
    except ValueError:      # 29 February -> 1 March
        lo = after.replace(year=after.year - 1, month=3, day=1)
    if start < lo:
        return lo, end, True
    return start, end, False


def day_bounds(start: dt.date, end: dt.date):
    """(first, last) UTC datetimes of the days start..end (whole seconds), last at most now."""
    lo = dt.datetime(start.year, start.month, start.day, tzinfo=UTC)
    hi = dt.datetime(end.year, end.month, end.day, tzinfo=UTC) + dt.timedelta(days=1, seconds=-1)
    return lo, min(hi, _utc_now())


def parse_time(value) -> dt.datetime | None:
    """A Plotly axis value ('2021-08-03 12:34:56.789'; ISO with T or Z also) as UTC."""
    if not isinstance(value, str):
        return None
    text = value.strip().replace(" ", "T").removesuffix("Z")
    text, _, frac = text.partition(".")
    try:
        t = dt.datetime.fromisoformat(text + ("." + frac[:6].ljust(6, "0") if frac else ""))
    except ValueError:
        return None
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


_X_RANGE0 = re.compile(r"^(xaxis\d*)\.range\[0\]$")
_X_RANGE = re.compile(r"^(xaxis\d*)\.range$")
_X_AUTO = re.compile(r"^xaxis\d*\.autorange$")


def zoom_target(relayout):
    """What a relayoutData of the figure asks for: "overview" (x autorange of any row), (lo,
    hi) UTC datetimes of a new x range (of any row: the x axes are matched), or None
    (anything else: autosize, a y axis only, ...)."""
    if not isinstance(relayout, dict):
        return None
    if any(_X_AUTO.match(k) and v is True for k, v in relayout.items()):
        return "overview"
    pair = None
    for k, v in relayout.items():
        m = _X_RANGE0.match(k)
        if m and f"{m.group(1)}.range[1]" in relayout:
            pair = [v, relayout[f"{m.group(1)}.range[1]"]]
            break
        if _X_RANGE.match(k):
            pair = v
            break
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        return None
    lo, hi = parse_time(pair[0]), parse_time(pair[1])
    if lo is None or hi is None:
        return None
    return (lo, hi) if lo <= hi else (hi, lo)


def clip_window(window, bounds):
    """The window cut to bounds (lo, hi), whole seconds, or None if nothing is left."""
    lo, hi = max(window[0], bounds[0]), min(window[1], bounds[1])
    lo, hi = lo.replace(microsecond=0), hi.replace(microsecond=0)
    return (lo, hi) if lo < hi else None


def _fmt_day(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%d")


def _fmt_time(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def info_parts(what: str, parts, note: str | None = None, loggers=None):
    """The info line of several results made one after the other: ``parts`` [(prefix or
    None, result)], each request line starting with its part's prefix (a kind, or for All
    loggers "<logger>, <kind>"); ``loggers``: the names of the loggers fetched (All loggers;
    an empty list says no logger has data in the period)."""
    requests = [(prefix, r) for prefix, res in parts for r in res.requests]
    api = texts.INFO_REQUESTS.format(requests=len(requests),
                                     seconds=sum(res.wall_seconds for _, res in parts),
                                     size=size_text(sum(res.bytes for _, res in parts)))
    lines = [html.Span(what, className="nuki-info-what"), html.Span(" · " + api, className="nuki-info-api")]
    out = [html.Div(lines)]
    if loggers is not None:
        out.append(html.Div(texts.INFO_LOGGERS.format(loggers="; ".join(loggers) or texts.INFO_NO_LOGGER),
                            className="nuki-info-loggers"))
    if note:
        out.append(html.Div(note, className="nuki-info-note"))
    out.append(html.Details([
        html.Summary(texts.INFO_DETAILS),
        html.Ul([html.Li((texts.INFO_REQUEST_KIND.format(kind=prefix) if prefix else "")
                         + texts.INFO_REQUEST_LINE.format(start=r.start, end=r.end, seconds=r.seconds,
                                                          size=size_text(r.bytes)))
                 for prefix, r in requests], className="nuki-requests"),
    ], className="nuki-details"))
    return out


def _full_what(lo, hi, bin_seconds, zoomed=False):
    if zoomed:
        what = texts.INFO_ZOOM.format(start=_fmt_time(lo), end=_fmt_time(hi))
        if bin_seconds is not None:
            what += " · " + texts.INFO_THINNED.format(start=_fmt_time(lo), end=_fmt_time(hi),
                                                       bin=bin_text(bin_seconds))
        return what
    if bin_seconds is None:
        return texts.INFO_FULL.format(start=_fmt_day(lo), end=_fmt_day(hi))
    return texts.INFO_THINNED.format(start=_fmt_day(lo), end=_fmt_day(hi), bin=bin_text(bin_seconds))


def zoomed_full(window, start: dt.date, end: dt.date):
    """(window, range, limited) of a Full load that keeps a zoom: ``window`` cut to the days
    start..end and to at most one year (its last year, as full_period; ``limited`` then
    True); ``range`` (lo, hi): the year up to the window's last day, within start..end (what
    autorange loads, and the profile's days). None if the window is outside the period."""
    w = clip_window(window, day_bounds(start, end))
    if w is None:
        return None
    first, _, limited = full_period(w[0].date(), w[1].date())
    if limited:
        w = (dt.datetime(first.year, first.month, first.day, tzinfo=UTC), w[1])
    a, b, _ = full_period(start, w[1].date())
    return w, day_bounds(a, b), limited


def heading(what: str | None, lo=None, hi=None, problem: str | None = None, times=False):
    """The heading above the figure (``data-heading``): ``what`` (describe()), the period
    lo..hi (dates, or with ``times`` date and time), and a problem (nothing drawn)."""
    if not what:
        return None
    text = what
    if lo is not None and hi is not None:
        fmt = _fmt_time if times else (lambda t: t.isoformat()[:10])
        text += texts.HEADING_SEP + texts.HEADING_PERIOD.format(start=fmt(lo), end=fmt(hi))
    out = [html.Span(text, className="nuki-heading-what")]
    if problem:
        out.append(html.Span(texts.HEADING_SEP + problem, className="nuki-heading-problem"))
    return out


def _daily_what(start: dt.date, end: dt.date, window=None) -> str:
    what = texts.INFO_DAILY.format(start=start.isoformat(), end=end.isoformat())
    if window:
        what += " · " + texts.INFO_ZOOM.format(start=_fmt_time(window[0]), end=_fmt_time(window[1]))
    return what


def zoom_window(target, view):
    """(window, limited) of a zoom or pan to ``target`` (lo, hi): cut to the selected period
    (``view["period"]``; older views: the loaded range) and, in Full, to at most one year
    (the year up to the window's end, as full_period; ``limited`` then True). None if the
    window is outside the period."""
    period = tuple(parse_time(t) for t in (view.get("period") or view["range"]))
    window = clip_window(target, period)
    if window is None or view["mode"] != "full":
        return (window, False) if window else None
    first, _, limited = full_period(window[0].date(), window[1].date())
    if limited:
        window = (dt.datetime(first.year, first.month, first.day, tzinfo=UTC), window[1])
    return window, limited


# ---- download (T12) ---------------------------------------------------------------------------

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOWNLOAD_ALL = "all"


def download_ticks(trigger, mast, all_value, values):
    """(logger options, ticked logger values, "All" value) of the download checklists after
    ``trigger`` changed ("download-all", "download-loggers", else the mast: reset to all)."""
    if mast is None:
        return [], [], []
    options = [{"label": lg["label"], "value": lg["value"]} for lg in mast.get("loggers") or []]
    every = [o["value"] for o in options]
    if trigger == "download-all":
        ticked = every if DOWNLOAD_ALL in (all_value or []) else []
    elif trigger == "download-loggers":
        ticked = [v for v in every if v in (values or [])]
    else:
        ticked = every
    return options, ticked, [DOWNLOAD_ALL] if every and len(ticked) == len(every) else []


def download_years(mast, values):
    """(year options, from year, to year) of the ticked loggers: their first..last year with
    data, default the whole span; ([], None, None) without data."""
    ticked = [lg for lg in (mast or {}).get("loggers", []) if lg["value"] in (values or [])]
    span = download.year_span(ticked)
    if span is None:
        return [], None, None
    return [{"label": str(y), "value": y} for y in range(span[0], span[1] + 1)], span[0], span[1]


def download_file(client: api_client.Client, masts, mast_name, values, from_year, to_year,
                  budget_s: float, now=None, *, choose_first: str = texts.CHOOSE_FIRST,
                  wording: download.Wording = download.NUKI):
    """(dcc.Download data or no_update, message) of a click on the download button.
    ``choose_first`` (no station chosen) and ``wording`` (the file name's prefix and the
    workbook's texts, download.Wording) are a page's own (PLAN_tsp-tabs T5; default nuki's)."""
    mast = find_mast(masts, mast_name)
    if mast is None:
        return no_update, _alert(choose_first, "warning")
    try:
        result = download.export(client, mast, values, from_year, to_year, budget_s, now, wording=wording)
    except download.DownloadError as e:
        return no_update, _alert(str(e), "warning")
    except api_client.ApiError as e:        # the client logged it
        return no_update, _alert(str(e), "danger")
    return (dcc.send_bytes(result.content, result.filename, type=XLSX_TYPE),
            texts.DOWNLOAD_DONE.format(filename=result.filename, size=size_text(len(result.content))))


# ---- the controls' callback bodies (the mast list, a mast's loggers, the period) -------------

def mast_list(client: api_client.Client, catalogue=None, *, unavailable: str = texts.MASTS_UNAVAILABLE,
              empty: str = texts.NO_MASTS):
    """(masts store, mast options, mast value, masts-message) of the page load: the mast list
    (``client.masts()``, or ``catalogue(client)`` when given: a page's own station list in the
    same shape, PLAN_tsp-tabs T2), the first mast chosen; an alert instead when it cannot be
    loaded (``unavailable``, with {reason}) or is empty (``empty``). An option's label is the
    entry's "label" when it has one (tsp: "<identifier> · <name>"), else its name."""
    try:
        masts = client.masts() if catalogue is None else catalogue(client)
    except api_client.ApiError as e:        # the client logged it
        return None, [], None, _alert(unavailable.format(reason=str(e)), "danger")
    if not masts:
        return [], [], None, _alert(empty, "warning")
    options = [{"label": m.get("label") or m["name"], "value": m["name"]} for m in masts]
    return masts, options, masts[0]["name"], None


def mast_with_loggers(client: api_client.Client, mast_name, masts, entry=None, *,
                      unavailable: str = texts.LOGGERS_UNAVAILABLE, gone: str = texts.CHOOSE_FIRST):
    """(mast, masts store, masts-message) when a mast is chosen: the mast with its loggers
    (``client.mast``, or ``entry(client, mast_name)`` when given, PLAN_tsp-tabs T2) and the
    masts store with it in place, message None. When the mast is not in the store, or cannot
    be loaded: (None, no_update, an alert (``unavailable`` with {reason}; ``gone`` when it is
    no longer in the metadata) or no_update). An entry's "label" (``mast_list``) is kept."""
    found = find_mast(masts, mast_name)
    if found is None:
        return None, no_update, no_update
    try:
        mast = client.mast(mast_name) if entry is None else entry(client, mast_name)
    except api_client.ApiError as e:        # the client logged it
        return None, no_update, _alert(unavailable.format(reason=str(e)), "danger")
    if mast is None:        # no longer in the API's metadata
        return None, no_update, _alert(gone, "warning")
    if "label" in found and "label" not in mast:
        mast = dict(mast, label=found["label"])
    return mast, [mast if m["name"] == mast_name else m for m in masts], None


def period_values(masts, logger_value):
    """(min, max, start, end, initial visible month) of the period picker for a logger value:
    its first..last day (all None without a period)."""
    period = logger_period(masts, logger_value)
    if period is None:
        return None, None, None, None, None
    first, last = period
    return first, last, first, last, last
