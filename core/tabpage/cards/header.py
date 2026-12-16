"""The station header (PLAN_station-map T3, T4; ``PageConfig.station_header``): at the top of the
tabs' box, above the tabs. Not a tab card (it has no scope and no tab data): the page places it
(core/tabpage/layout.py ``tab_section``) and registers its callback (core/tabpage/callbacks.py).

Left: the loaded station's name as a headline, its coordinates (``coordinates``: WGS84 decimal
degrees, the elevation when known, a note for an approximate position) and a slot for a short
site description (none exists yet: hidden while empty). Right, with a map token
(``PageConfig.map_token``, DATAFORSYNINGEN_TOKEN): a satellite map (col-md-4: at most a third
of the box, below the text on narrow screens), drawn in the browser by core/assets/stationmap.js
(Leaflet, EPSG:3574, Dataforsyningen's gl_satellitfoto WMS, as find_artek) from two stores:

    station-map-config  {"token", "attribution"}: static, in the page (the browser fetches the
                        map images with the token, so it has to be in the page)
    station-map-data    ``markers(model, masts)``: the loaded station's markers ("current", one
                        per distinct location of its installations, with a permanent label)
                        and the other stations of the catalogue ("others", light grey, a hover label; a click opens one)

The header follows the station model (``model``), so it shows the loaded station as the tabs
do: tsp (Load button) the last Load, nothing before the first one; nuki's v3 page (live) the
picked station. Everything comes from the model and the catalogue the page has already
fetched: no API request of its own.

Component ids (strings, the page's):

    station-header        the header (hidden without a loaded station)
    station-name          the headline: the catalogue entry's label (else its name, else the
                          station identifier)
    station-coords        the coordinates line (hidden without a location)
    station-description   the site description slot (hidden while empty: always, for now)
    station-map-col       the map's column (only with a token; "d-none" without a location)
    station-map           the map's element (Leaflet's container; never re-rendered by Dash)
    station-map-config, station-map-data, station-map-drawn   the stores (only with a token)
"""
from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import ClientsideFunction, Input, Output, State, dcc, html

from .. import query, texts

NAME = "header"
MAP_HIDDEN = "d-none"           # the map column's class without a location to show
MAP_COL = "nuki-v3-station-map-col"


# ---- pure helpers (no Dash, no HTTP) ---------------------------------------------------------

def _degrees(value: float, template: str, hemispheres: tuple) -> str:
    value = round(value, 5)
    hemisphere = hemispheres[0] if value >= 0 else hemispheres[1]
    return template.format(value=abs(value), hemisphere=hemisphere)


def coordinates(location) -> str | None:
    """The coordinates line of a location ({"lat", "lon", "elevation", "position_quality"},
    core.mdb.api_client.location): "66.93947° N, 53.67321° W (WGS84), 25 m a.s.l." plus
    " (approximate position)" for the qualities in texts.APPROXIMATE_QUALITIES; None without
    a location."""
    if not location or location.get("lat") is None or location.get("lon") is None:
        return None
    text = texts.COORDS.format(lat=_degrees(location["lat"], texts.COORD_LAT, texts.HEMISPHERES_LAT),
                               lon=_degrees(location["lon"], texts.COORD_LON, texts.HEMISPHERES_LON))
    elevation = location.get("elevation")
    if elevation is not None:
        text += texts.COORDS_ELEVATION.format(elevation=int(round(elevation)))
    if location.get("position_quality") in texts.APPROXIMATE_QUALITIES:
        text += texts.COORDS_APPROXIMATE
    return text


def entry_of(model, masts) -> dict | None:
    """The catalogue entry of the model's station (None when it is not in the list)."""
    return query.entry_for(masts, (model or {}).get("station"))


def headline(model, masts) -> str | None:
    """The station's headline: its catalogue entry's label, else its name, else the station
    identifier; None without a model."""
    station = (model or {}).get("station")
    if not station:
        return None
    entry = entry_of(model, masts) or {}
    return entry.get("label") or entry.get("name") or station


def station_location(model) -> dict | None:
    """The location the header shows: the station's, else the first installation's."""
    model = model or {}
    if model.get("location"):
        return model["location"]
    return next((i["location"] for i in model.get("installations") or [] if i.get("location")), None)


def _key(location) -> tuple:
    return round(location["lat"], 6), round(location["lon"], 6)


def markers(model, masts) -> dict | None:
    """The map's markers for the station model and the catalogue ``masts`` (JSON, for
    core/assets/stationmap.js), or None without a model:

        {"station": "<identifier>",
         "current": [{"lat", "lon", "label", "installations"}, ...],   one per distinct
                    location of the installations (their effective locations; installations at
                    one place share a marker); "label" the station's name (the permanent label),
                    "installations" the names of the installations there, in order (shown below
                    the name on hover); only the station's own location (no installations) when
                    no installation has one; [] without any location
         "others": [{"lat", "lon", "label", "station"}, ...]}    the catalogue's other
                    stations with a location, labelled as their dropdown entries (label, else
                    name); "station" the entry's station (query.station_of), which a click on
                    the marker opens (the page's ``?st=`` link)

    The station's name in the labels is its entry's name (tsp: the identifier, nuki: the
    mast), else the identifier."""
    station = (model or {}).get("station")
    if not station:
        return None
    entry = entry_of(model, masts) or {}
    name = entry.get("name") or station
    groups: dict = {}
    for inst in model.get("installations") or []:
        loc = inst.get("location")
        if not loc:
            continue
        group = groups.setdefault(_key(loc), {"lat": loc["lat"], "lon": loc["lon"], "names": []})
        label = inst.get("label") or inst.get("identifier")
        if label and label not in group["names"]:
            group["names"].append(label)
    if not groups and model.get("location"):
        loc = model["location"]
        groups[_key(loc)] = {"lat": loc["lat"], "lon": loc["lon"], "names": []}
    current = [{"lat": g["lat"], "lon": g["lon"], "label": name, "installations": g["names"]}
               for g in groups.values()]
    here = {str(s).casefold() for s in entry.get("station_identifiers") or [station]}
    others = []
    for other in masts or []:
        ids = {str(s).casefold() for s in (other or {}).get("station_identifiers") or []}
        loc = (other or {}).get("location")
        if not loc or ids & here:
            continue
        others.append({"lat": loc["lat"], "lon": loc["lon"],
                       "label": other.get("label") or other.get("name") or "",
                       "station": query.station_of(other)})
    return {"station": station, "current": current, "others": others}


def values(model, masts, with_map: bool) -> tuple:
    """The header callback's outputs for a station model: (hidden, name, coordinates,
    coordinates hidden, description, description hidden) and, ``with_map``, (map data, map
    column class)."""
    name = headline(model, masts)
    coords = coordinates(station_location(model)) if name else None
    description = None          # no site descriptions yet (roadmap R7)
    out = (name is None, name, coords, coords is None, description, not description)
    if with_map:
        data = markers(model, masts) if name else None
        shown = bool(data and data["current"])
        out += (data if shown else None, MAP_COL if shown else f"{MAP_COL} {MAP_HIDDEN}")
    return out


# ---- layout and callbacks --------------------------------------------------------------------

def layout(token: str = ""):
    """The header (hidden until a station is loaded); with a ``token`` the map column and the
    map's stores. Without a token nothing of the map is in the page."""
    text = dbc.Col([
        html.H2(id="station-name", className="nuki-v3-station-name"),
        html.P(id="station-coords", hidden=True, className="nuki-info nuki-v3-station-coords"),
        html.P(id="station-description", hidden=True, className="nuki-v3-station-description"),
    ], xs=12, md=True)
    columns = [text]
    if token:
        columns.append(dbc.Col([
            dcc.Store(id="station-map-config", data={"token": token, "attribution": texts.MAP_ATTRIBUTION}),
            dcc.Store(id="station-map-data"),
            dcc.Store(id="station-map-drawn"),
            html.Div(id="station-map", className="nuki-v3-station-map"),
        ], id="station-map-col", xs=12, md=4, className=f"{MAP_COL} {MAP_HIDDEN}"))
    return html.Div(dbc.Row(columns, className="gy-2"), id="station-header", hidden=True,
                    className="nuki-v3-station-header mb-3")


def register(app, with_map: bool) -> None:
    """The header's callback (model -> the header's parts; ``values``) and, ``with_map``, the
    map's clientside callback (``dash_clientside.nuki.stationMap``, core/assets/stationmap.js:
    makes the map once, then moves its markers and view)."""
    outputs = [Output("station-header", "hidden"), Output("station-name", "children"),
               Output("station-coords", "children"), Output("station-coords", "hidden"),
               Output("station-description", "children"), Output("station-description", "hidden")]
    if with_map:
        outputs += [Output("station-map-data", "data"), Output("station-map-col", "className")]

    @app.callback(*outputs, Input("model", "data"), State("masts", "data"))
    def show_header(model, masts):
        return values(model, masts, with_map)

    if with_map:
        app.clientside_callback(
            ClientsideFunction(namespace="nuki", function_name="stationMap"),
            Output("station-map-drawn", "data"),
            Input("station-map-data", "data"),
            State("station-map-config", "data"),
        )
