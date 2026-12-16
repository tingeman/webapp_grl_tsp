"""Plotly figures in the style of the pypf trumpet plots (pypf.db.boreholes.plot_trumpet and
the owner's poster figures).

    timeseries_figure(series, station, device, year)   daily means per sensor, year band
    year_band(year)                                     the band's shape/label (for a Patch)
    trumpet_figure(t, station, x_range, depth_max)      max/min/average versus depth
    empty_figure(message)                               a placeholder with a message

Input is the plain data of core/trumpet.py (``timeseries()`` items, one ``trumpet()`` dict).
The figures only draw: no computation of values happens here.
"""
from __future__ import annotations

import plotly.graph_objects as go
from plotly.colors import sample_colorscale

from . import texts

FONT = ("system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, "
        "'Noto Sans', 'Liberation Sans', sans-serif")
INK = "#212529"
MUTED = "#6c757d"
ACCENT_BAND = "rgba(29, 79, 145, 0.10)"     # the page accent (#1d4f91), light

# pypf / matplotlib colours: 'r', 'b', 'g', the active layer and permafrost patches
MAX_COLOR = "#ff0000"
MIN_COLOR = "#0000ff"
MEAN_COLOR = "#008000"
ACTIVE_LAYER = "#FFE4E4"
PERMAFROST = "#99CCFF"
GRID = "#9e9e9e"

# Depth colours of the time series: Plasma from orange (shallow, warm) to dark blue (deep)
DEPTH_SCALE = "Plasma"
DEPTH_SCALE_RANGE = (0.78, 0.02)

TS_HEIGHT = 440
TR_HEIGHT = 600


def _base_layout(height: int) -> dict:
    return dict(
        template="none",
        height=height,
        font=dict(family=FONT, size=13, color=INK),
        paper_bgcolor="white",
        plot_bgcolor="white",
        hoverlabel=dict(font=dict(family=FONT)),
    )


def empty_figure(message: str, height: int = TS_HEIGHT) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        **_base_layout(height),
        xaxis=dict(visible=False), yaxis=dict(visible=False),
        margin=dict(l=20, r=20, t=20, b=20),
        annotations=[dict(text=message, x=0.5, y=0.5, xref="paper", yref="paper",
                          showarrow=False, font=dict(size=15, color=MUTED))],
    )
    return fig


# ---- time series --------------------------------------------------------------------------

def depth_colors(n: int) -> list[str]:
    """n colours, shallow (warm) to deep (cool), evenly spaced by rank."""
    if n <= 0:
        return []
    hi, lo = DEPTH_SCALE_RANGE
    points = [hi] if n == 1 else [hi + (lo - hi) * i / (n - 1) for i in range(n)]
    return sample_colorscale(DEPTH_SCALE, points)


def year_band(year: int | None) -> tuple[dict, dict]:
    """(shape, annotation) marking the hydrological year ``year`` in the time series. With
    year None both are invisible (they keep their place: index 0 of shapes/annotations)."""
    if year is None:
        return (dict(type="rect", xref="x", yref="paper", x0=None, x1=None, y0=0, y1=1,
                     visible=False, line=dict(width=0), fillcolor=ACCENT_BAND, layer="below"),
                dict(text="", visible=False, x=None, y=1, xref="x", yref="paper", showarrow=False))
    x0, x1 = f"{year}-08-01", f"{year + 1}-08-01"
    shape = dict(type="rect", xref="x", yref="paper", x0=x0, x1=x1, y0=0, y1=1, visible=True,
                 line=dict(width=0), fillcolor=ACCENT_BAND, layer="below")
    label = dict(text=f"{year}–{year + 1}", visible=True, x=f"{year + 1}-02-01", y=1,
                 xref="x", yref="paper", yanchor="bottom", showarrow=False,
                 font=dict(size=11, color=MUTED))
    return shape, label


def sparse(s: dict) -> bool:
    """True if a series is mostly short pieces (old manual readings, a few days apart): a
    line alone would hide them, so it gets markers. Pieces average fewer than 3 points."""
    gaps = sum(1 for v in s["mean"] if v is None)
    return len(s["mean"]) - gaps < 3 * (gaps + 1)


RAW_MARKERS_MAX = 300      # raw lines with at most this many points also get markers


def raw_mode(s: dict) -> str:
    """Trace mode of a raw series: markers too when there are few points (a zoomed-in view,
    old manual readings), so single points stay visible."""
    n = sum(1 for v in s["mean"] if v is not None)
    return "lines+markers" if n <= RAW_MARKERS_MAX else "lines"


def timeseries_figure(series: list[dict], station: str, device: str,
                      year: int | None = None, resolution: str = "daily",
                      revision: str | None = None,
                      x_range: list | None = None) -> go.Figure:
    """One line per sensor, coloured by depth, breaks at gaps (None points); a light band
    marks ``year``. ``resolution`` "daily" (default): daily means, hover with the day's min
    and max, sparse series (see ``sparse``) with markers too. "raw": the measurements
    (rawseries.thin items), hover with depth, time and value, ``meta`` of each trace = the
    column key (for matching when a zoom replaces the data). ``revision``: the figure's
    ``uirevision`` (default station|device); a new value resets the user's zoom.
    ``x_range`` [lo, hi]: the x axis is set to it explicitly (autorange off), so a redraw
    keeps the visible window without relying on the browser keeping the zoom."""
    if not series:
        return empty_figure(texts.TS_EMPTY)
    raw = resolution == "raw"
    fig = go.Figure()
    for s, color in zip(series, depth_colors(len(series))):
        name = texts.TS_TRACE.format(depth=s["depth"])
        if raw:
            fig.add_trace(go.Scatter(
                x=s["dates"], y=s["mean"], name=name, meta=s["key"], mode=raw_mode(s),
                line=dict(color=color, width=1.5), marker=dict(color=color, size=4),
                connectgaps=False, hovertemplate=texts.TS_HOVER_RAW.format(name=name)))
            continue
        fig.add_trace(go.Scatter(
            x=s["dates"], y=s["mean"], customdata=list(zip(s["min"], s["max"])),
            name=name, mode="lines+markers" if sparse(s) else "lines",
            line=dict(color=color, width=1.5), marker=dict(color=color, size=4),
            connectgaps=False, hovertemplate=texts.TS_HOVER.format(name=name)))
    shape, label = year_band(year)
    n = len(series)
    fig.update_layout(
        **_base_layout(TS_HEIGHT),
        title=dict(text=(texts.TS_TITLE_RAW if raw else texts.TS_TITLE).format(station=station, device=device),
                   x=0, xref="paper", xanchor="left", font=dict(size=15)),
        margin=dict(l=60, r=20, t=80, b=40),
        xaxis=dict(type="date", showgrid=True, gridcolor="#e9ecef", showline=True,
                   linecolor="#adb5bd", ticks="outside", tickcolor="#adb5bd"),
        yaxis=dict(title=dict(text=texts.TS_YAXIS), showgrid=True, gridcolor="#e9ecef",
                   zeroline=True, zerolinecolor="#adb5bd", zerolinewidth=1, showline=True,
                   linecolor="#adb5bd", ticks="outside", tickcolor="#adb5bd"),
        legend=dict(title=dict(text=texts.TS_LEGEND), orientation="v", x=1.01, y=1,
                    font=dict(size=12), itemclick="toggle", itemdoubleclick="toggleothers"),
        hovermode="closest",
        shapes=[shape],
        annotations=[label],
        updatemenus=[dict(
            type="buttons", direction="right", x=1, xanchor="right", y=1.12, yanchor="bottom",
            showactive=False, pad=dict(r=0, t=0), bgcolor="white", bordercolor="#ced4da",
            font=dict(size=12),
            buttons=[
                dict(label=texts.TS_ALL_ON, method="restyle", args=[{"visible": [True] * n}]),
                dict(label=texts.TS_ALL_OFF, method="restyle",
                     args=[{"visible": ["legendonly"] * n}]),
            ])],
        uirevision=revision or f"{station}|{device}",
    )
    if x_range:
        fig.update_xaxes(range=list(x_range), autorange=False)
    return fig


# ---- trumpet ------------------------------------------------------------------------------

def coverage_text(t: dict) -> str:
    """'63' or '5–37': the per-depth coverage of a year (valid days / days of the year) in
    %, as a range over the depths."""
    days = t.get("days_in_year") or 365
    vals = sorted({round(100 * n / days) for n in t.get("valid_days") or []})
    if not vals:
        return "0"
    return str(vals[0]) if len(vals) == 1 else f"{vals[0]}–{vals[-1]}"


def legend_title(t: dict, station: str) -> str:
    lines = [texts.TR_HOLE.format(station=station), texts.TR_PERIOD.format(period=t["period"])]
    lines.append(texts.TR_ALT.format(alt=t["alt"]) if t.get("alt") is not None else texts.TR_ALT_NA)
    z = t.get("zaa")
    if z:
        lines.append((texts.TR_TZAA if z["exact"] else texts.TR_T).format(
            temperature=z["temperature"], depth=z["depth"]))
    if not t.get("complete"):
        lines.append(texts.TR_COVERAGE.format(coverage=coverage_text(t)))
    if t.get("mode") == "extremes":
        lines.append(texts.TR_MODE_EXTREMES)
    return "<br>".join(lines)


def trumpet_figure(t: dict | None, station: str, x_range: list | None,
                   depth_max: float | None) -> go.Figure:
    """The trumpet curve of one year (a trumpet.trumpet() dict), pypf style. The axes come
    from the whole loaded record (x_range of the mode, depth_max), so they do not change
    while sliding through the years."""
    if t is None:
        return empty_figure(texts.TR_EMPTY, TR_HEIGHT)
    x_lo, x_hi = x_range or [-30, 20]
    y_max = (depth_max or 1.0) * 1.05
    fig = go.Figure()
    for key, name, color in (("max", texts.TR_MAX, MAX_COLOR), ("min", texts.TR_MIN, MIN_COLOR),
                             ("mean", texts.TR_MEAN, MEAN_COLOR)):
        fig.add_trace(go.Scatter(
            x=t[key], y=t["depths"], name=name, mode="lines+markers",
            line=dict(color=color, width=2), marker=dict(color=color, size=5),
            hovertemplate=texts.TR_HOVER.format(name=name)))

    shapes = [dict(type="line", xref="x", yref="paper", x0=0, x1=0, y0=0, y1=1,
                   line=dict(color="black", width=1.5, dash="dash"), layer="between")]
    annotations = []
    alt = t.get("alt")
    if alt is not None:
        shapes[:0] = [
            dict(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=0, y1=alt,
                 fillcolor=ACTIVE_LAYER, line=dict(width=0), layer="below"),
            dict(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=alt, y1=y_max,
                 fillcolor=PERMAFROST, line=dict(width=0), layer="below"),
            dict(type="line", xref="paper", yref="y", x0=0, x1=1, y0=alt, y1=alt,
                 line=dict(color="black", width=1), layer="below"),
        ]
        annotations = [
            dict(text=texts.TR_ACTIVE, xref="paper", yref="y", x=0.98, y=alt, xanchor="right",
                 yanchor="bottom", yshift=3, showarrow=False, font=dict(size=15)),
            dict(text=texts.TR_PERMAFROST, xref="paper", yref="y", x=0.98, y=alt,
                 xanchor="right", yanchor="top", yshift=-3, showarrow=False, font=dict(size=15)),
        ]
    if not t["depths"]:
        annotations.append(dict(text=texts.TR_EMPTY_YEAR.format(period=t["period"]), x=0.5,
                                y=0.5, xref="paper", yref="paper", showarrow=False,
                                font=dict(size=15, color=MUTED)))
    axis = dict(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False, showline=True,
                linecolor="black", mirror=True, ticks="outside", tickcolor="black")
    fig.update_layout(
        **_base_layout(TR_HEIGHT),
        margin=dict(l=70, r=20, t=70, b=20),
        xaxis=dict(axis, title=dict(text=texts.TR_XAXIS), side="top", range=[x_lo, x_hi]),
        yaxis=dict(axis, title=dict(text=texts.TR_YAXIS), range=[y_max, 0]),
        legend=dict(x=0.015, y=0.015, xanchor="left", yanchor="bottom",
                    bgcolor="rgba(255,255,255,0.8)", bordercolor="#c8c8c8", borderwidth=1,
                    title=dict(text=legend_title(t, station), font=dict(size=13)),
                    font=dict(size=13), itemclick=False, itemdoubleclick=False),
        shapes=shapes,
        annotations=annotations,
        hovermode="closest",
        uirevision=f"{station}|{t.get('mode')}",
    )
    return fig
