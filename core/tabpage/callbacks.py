"""Callbacks of the tab page (nuki's v3 page, docs/archive/PLAN_v3-layout_COMPLETE.md, T3; in
core/tabpage/ since PLAN_tsp-tabs T2; the Load button and the query since T3).

``register(app, client, config)`` attaches them with ``app.callback`` to the page's Dash
instance only (never the global ``dash.callback``: see core/tabpage/__init__.py), then lets
every card module (``tabs.all_card_modules()``) register its own. The control callbacks reuse
the shared bodies (``core.mdb.controls.mast_list``, ``mast_with_loggers``, ``period_values``,
``logger_options``), with the station list and entry of the PageConfig (``catalogue``,
``entry``).

The query and the ``loaded`` store (PLAN_tsp-tabs T3, "The URL is the loaded state"; the
query's form: core/tabpage/query.py)
------------------------------------------------------------------------------------------
``loaded`` holds the loaded state: the page's query parsed and completed (``resolve``: the
station's entry, a logger of that entry, else its default; the logger's period unless the
query has one; Daily unless it says Full; the tab ``in`` it asks for), or None.

- ``load_masts`` (``url`` pathname and search: the page load, back/forward, a Load) is the
  only callback that reads the query. A link (``st``, ``in``, ``n``) is resolved first
  against the station list and the cached v1 metadata (core/tabpage/links.py: old
  identifiers, case ignored; no request of its own); its note, if any, goes into
  ``link-note`` (``clear_link_note`` removes it when another station is picked). It sets the
  station list, the station dropdown (the query's station; else, without a link, the first
  entry with PageConfig.preselect_station; else none: a link that selects nothing selects
  nothing, also on nuki), ``loaded`` and Daily/Full. A resolved link carries the current
  identifiers and no ``n``, so the address bar then shows its clean form (``url_query``).
  ``fill_mast`` and ``set_period`` then take the logger and the period from ``loaded`` while
  they match it (same entry, same logger), else the defaults:
  so the controls show the query, and switching back to the loaded station or logger shows
  the loaded settings again.
- Nothing writes ``url.search`` except ``press_load`` (the Load button, a user action): so
  controls -> query -> controls cannot loop, and one Load is one load.
- ``url_query`` (``loaded`` and the open tab) gives the query the address bar should show:
  ``query.build`` of the loaded state, with ``in`` = the open tab when it is an installation
  of the loaded station (none for Recording devices). A clientside callback (``REPLACE_JS``)
  writes it with ``history.replaceState`` when it differs from the address bar: no history
  entry and no callback (dcc.Location does not see it; its ``search`` keeps the value it
  had, which only ``press_load`` and back/forward change). A link in a short form (``?st=X``)
  so shows its full form once loaded.

With PageConfig.load_button (the tsp page): the tabs show ``loaded``
--------------------------------------------------------------------
- ``press_load`` (Load): the controls (``control_state``) into ``url.search`` (dcc.Location,
  refresh=False: ``history.pushState``, one history entry), with ``in`` = the open tab when
  the station stays; nothing when they load the same as ``loaded`` (``query.same_load``).
- ``load_model`` (``loaded``): the loaded station's model into ``model`` (cached v2
  metadata; nothing when the station is the model's already, so a Load of the same station
  keeps the tab stores and their data). The tabs, their stores and the tab content follow
  ``model``: tabs and data always belong to the loaded station, while the station dropdown
  (with the logger list and the period picker) is a draft until Load.
- ``set_tabs`` (``model``, ``loaded``): the tabs for the loaded logger; the tab ``loaded``
  asks for (``in``), else the open one, else the first enabled one.
- ``show_tab`` (the tab, the stores, ``loaded``): the tab's request from ``loaded``, never
  from the controls: a control change fetches nothing.
- ``settings_note`` (the controls, ``loaded``): texts.SETTINGS_CHANGED above the tabs while
  the controls differ from ``loaded``.
- Before any Load (no query) ``loaded`` is None: no model, no tabs, no measurement request.

Without (nuki v3): the tabs follow the controls, as before T3
--------------------------------------------------------------
``fill_mast`` sets ``model`` from the dropdown and ``show_tab`` builds the request from the
live controls (data flow below, unchanged); ``track_controls`` copies the controls into
``loaded`` (so the query follows them, written with replaceState: no history entries), and
``set_tabs`` opens the tab of the query's ``in`` when the open tab is not one of the station.

Data flow:

1. Page load (``url``): the station list (PageConfig.catalogue; nuki: the mast list, v1
   metadata, cached) into ``masts``, the query's station selected, else the first one when
   PageConfig.preselect_station (else none: nothing below happens until the user picks one).
2. Mast: its loggers (PageConfig.entry; nuki: as v2) and its station model
   (``client.station_model``: the same cached v2 metadata of the station, so no extra request) into ``model``; the logger
   options, default "All loggers" when the mast has 2 or more (else its one logger).
3. Logger: the period picker (as v2).
4. Model -> ``tab-stores``: one empty data store per tab.
   Model or logger -> ``tabs``: the tabs (labels, disabled for a single logger that never
   recorded the installation), the active tab kept while it is enabled, else the first
   enabled one; ``tabs-note`` while some are disabled.
5. Active tab, logger, period or Daily/Full (after the new stores, ``tab-stores-rev``) ->
   ``tab-content``: the active tab's header, its data request and status, and its cards
   only (lazy: the other tabs' cards do not exist, so they fetch nothing). The tab's data:
   cards/data.py (the loader runs on the new content; it fetches only when the tab's key
   store holds another key).

6. Model -> the station header (PageConfig.station_header; cards/header.py): the model's
   station, its location and its installations', the catalogue entry from ``masts``; no
   request. It so shows the loaded station (tsp: the last Load; nuki: the picked one).

With PageConfig.load_button steps 2 (the model), 4 and 5 take the station, logger, period and
Daily/Full from ``loaded`` instead (above).
"""
from __future__ import annotations

import logging

import dash_bootstrap_components as dbc
from dash import Input, Output, State, dcc, no_update

from core.mdb import api_client
from core.mdb import controls

from . import layout, links, query, tabs, texts
from .cards import PageContext, compare, data, header
from .pageconfig import PageConfig, map_token

logger = logging.getLogger("core.tabpage")

# the address bar's query, written without a history entry (url-query -> url-written)
REPLACE_JS = """function (q) {
    if (typeof q !== "string") { return window.dash_clientside.no_update; }
    if (window.location.search !== q) {
        window.history.replaceState(window.history.state, "",
                                    window.location.pathname + q + window.location.hash);
    }
    return q;
}"""


def _alert(text: str, color: str):
    return dbc.Alert(text, color=color, className="nuki-alert mb-3", dismissable=False)


def default_logger_value(mast) -> str | None:
    """The v3 default of the logger dropdown: "All loggers" for a mast with 2 or more
    loggers, else its one logger (None without loggers)."""
    loggers = (mast or {}).get("loggers") or []
    if len(loggers) >= 2:
        return controls.all_value(mast["name"])
    return loggers[0]["value"] if loggers else None


station_of = query.station_of       # the station identifier of a dropdown entry


def tab_children(items) -> list:
    return [dcc.Tab(label=it["label"], value=it["scope"], disabled=it["disabled"],
                    className="nuki-v3-tab-label", disabled_className="nuki-v3-tab-disabled")
            for it in items]


def tab_content(model, scope, logger_value, start, end, resolution, empty: str = texts.TABS_EMPTY):
    """The active tab's content: header, the data request and status (a tab with a fetcher,
    cards/data.py), cards; ``empty`` (PageConfig.tabs_empty) without a model or tab."""
    if not model or scope is None:
        return empty
    tab = tabs.tab_context(model, scope, logger_value)
    fetch = tabs.fetcher_of(scope, tab.kind)
    status = None
    if fetch and not tab.disabled:
        inst = tab.installation or {}
        cmp_card = tabs.compare_card(scope, tab.kind)
        items = (compare.request_items(compare.available(tab, cmp_card.own_series))
                 if cmp_card is not None else None)
        req = data.request(model, scope, logger_value, start, end, resolution,
                           tabs.card_names(scope, tab.kind), fetch,
                           label=inst.get("prefix") or inst.get("label") or scope, compare=items)
        status = data.status(scope, req)
    return layout.tab_content(model, scope, logger_value, status, empty)


def period_values(config: PageConfig, masts, logger_value):
    """(min, max, start, end, initial visible month) of the period picker for a logger value
    (``controls.period_values``: the logger's first..last day), with
    PageConfig.default_period: start..end that period instead, the range widened to include
    it (all None without a logger)."""
    lo, hi, start, end, month = controls.period_values(masts, logger_value)
    if config.default_period is None or logger_value is None:
        return lo, hi, start, end, month
    first, last = (query.day(d) for d in config.default_period())
    return min(lo or first, first), max(hi or last, last), first, last, last


def station_entry(client, config: PageConfig, name, masts):
    """``controls.mast_with_loggers`` with the PageConfig's entry function and wording."""
    return controls.mast_with_loggers(client, name, masts, config.entry, unavailable=config.loggers_unavailable,
                                      gone=config.choose_station)


# ---- the query and the loaded state (PLAN_tsp-tabs T3) --------------------------------------

def link_metadata(client):
    """The v1 metadata for resolving a link (core/tabpage/links.py): ``client.metadata_v1()``,
    cached (the station list is made from it, so no request of its own); None when the client
    has none or it cannot be loaded (then only the station list's stations are known)."""
    fetch = getattr(client, "metadata_v1", None)
    if fetch is None:
        return None
    try:
        return fetch()
    except api_client.ApiError:     # the client logged it
        return None


def resolve(client, config: PageConfig, masts, q: dict):
    """(loaded state, station list) of a parsed query ``q`` (query.parse; a link resolved by
    links.resolve): the state {"st", "mast" (the entry's name), "logger", "from", "to", "res",
    "in"}, the missing parts the page's defaults (the entry's default logger, that logger's
    period, Daily); a logger that is not one of the entry's gives the default; the station
    list ``masts`` with the entry's loggers filled in. (None, masts) without a station, for a
    station not in ``masts``, or when its loggers cannot be loaded (cached metadata: the same
    request fill_mast makes)."""
    entry = query.entry_for(masts, q.get(query.ST))
    if entry is None:
        return None, masts
    mast, filled, _message = station_entry(client, config, entry["name"], masts)
    if mast is None:
        return None, masts
    values = [o["value"] for o in controls.logger_options(mast)]
    logger_value = q.get(query.LOGGER) if q.get(query.LOGGER) in values else default_logger_value(mast)
    _lo, _hi, start, end, _month = period_values(config, filled, logger_value)
    start, end = q.get(query.FROM) or query.day(start), q.get(query.TO) or query.day(end)
    if start and end and start > end:       # one of them from the query: the defaults
        _lo, _hi, start, end, _month = period_values(config, filled, logger_value)
        start, end = query.day(start), query.day(end)
    return {query.ST: station_of(entry), "mast": entry["name"], query.LOGGER: logger_value,
            query.FROM: start, query.TO: end, query.RES: q.get(query.RES) or query.DEFAULT_RES,
            query.IN: q.get(query.IN)}, filled


def control_state(masts, mast_name, logger_value, start, end, resolution) -> dict | None:
    """The state the controls show, in the form of ``loaded`` (no "in"); None without a
    station in the list."""
    st = station_of(controls.find_mast(masts, mast_name))
    if st is None:
        return None
    return {query.ST: st, "mast": mast_name, query.LOGGER: logger_value, query.FROM: query.day(start),
            query.TO: query.day(end), query.RES: resolution or query.DEFAULT_RES}


def loaded_logger(loaded, mast_name, options):
    """The logger of ``loaded`` when it is of the entry ``mast_name`` and one of its options."""
    if not loaded or loaded.get("mast") != mast_name:
        return None
    value = loaded.get(query.LOGGER)
    return value if value in {o["value"] for o in options or []} else None


def pick_tab(items, *candidates):
    """The first candidate that is an enabled tab of ``items``, else the first enabled tab
    (None without one)."""
    enabled = [it["scope"] for it in items if not it["disabled"]]
    for c in candidates:
        if c is not None and c in enabled:
            return c
    return enabled[0] if enabled else None


def model_station(model):
    return (model or {}).get("station")


def wanted_tab(loaded, model):
    """The tab ``loaded`` asks for ("in"), when it is about the model's station."""
    if not loaded or loaded.get(query.ST) != model_station(model):
        return None
    return loaded.get(query.IN)


def address_query(loaded, scope, model) -> str | None:
    """The query the address bar should show: ``loaded`` with ``in`` = the open tab ``scope``
    when it is an installation of the loaded station's model; None without a loaded state."""
    if not loaded or not loaded.get(query.ST):
        return None
    state = query.load_part(loaded)
    if model_station(model) == loaded[query.ST] and tabs.find_installation(model, scope) is not None:
        state[query.IN] = scope
    return query.build(state)


def load_query(state, loaded, scope, model) -> str | None:
    """The query of a Load: the controls' ``state`` with ``in`` = the open tab when the
    station stays (an installation tab); None when there is nothing to load (no station) or
    it loads the same as ``loaded``."""
    if state is None or query.same_load(state, loaded):
        return None
    state = query.load_part(state)
    if model_station(model) == state[query.ST] and tabs.find_installation(model, scope) is not None:
        state[query.IN] = scope
    return query.build(state)


def register(app, client: api_client.Client, config: PageConfig):
    """Register the page's callbacks on ``app`` (the page's Dash instance), using ``client``
    and ``config`` (a PageConfig), and those of its cards."""

    @app.callback(
        Output("masts", "data"),
        Output("mast", "options"),
        Output("mast", "value"),
        Output("masts-message", "children"),
        Output("loaded", "data"),
        Output("resolution", "value"),
        Output("link-note", "children"),
        Input("url", "pathname"),
        Input("url", "search"),
    )
    def load_masts(_pathname, search):
        masts, options, value, message = controls.mast_list(client, config.catalogue,
                                                            unavailable=config.stations_unavailable,
                                                            empty=config.no_stations)
        q, note, link = query.parse(search), None, False
        if masts and links.is_link(q):
            link = True
            q, note = links.resolve(q, masts, link_metadata(client))
        loaded, filled = resolve(client, config, masts, q) if masts else (None, masts)
        note = _alert(note, "warning") if note else None
        if loaded is not None:
            return filled, options, loaded["mast"], message, loaded, loaded[query.RES], note
        # a link that selects nothing: nothing selected (also with preselect_station), so
        # the note is what the page shows
        value = value if config.preselect_station and not link else None
        return masts, options, value, message, None, no_update, note

    @app.callback(
        Output("link-note", "children", allow_duplicate=True),
        Input("mast", "value"),
        State("loaded", "data"),
        prevent_initial_call=True,
    )
    def clear_link_note(mast_name, loaded):
        """The link's note goes when the user picks another station (not the link's)."""
        if mast_name is None or (loaded or {}).get("mast") == mast_name:
            return no_update
        return None

    @app.callback(
        Output("masts", "data", allow_duplicate=True),
        Output("model", "data"),
        Output("logger", "options"),
        Output("logger", "value"),
        Output("masts-message", "children", allow_duplicate=True),
        Input("mast", "value"),
        State("masts", "data"),
        State("loaded", "data"),
        prevent_initial_call=True,
    )
    def fill_mast(mast_name, masts, loaded):
        mast, masts, message = station_entry(client, config, mast_name, masts)
        if mast is None:
            return masts, no_update if config.load_button else None, [], None, message
        options = controls.logger_options(mast)
        value = loaded_logger(loaded, mast_name, options) or default_logger_value(mast)
        if config.load_button:      # the model is the loaded station's (load_model)
            return masts, no_update, options, value, message
        try:
            model = client.station_model(station_of(mast))
        except api_client.ApiError as e:        # the client logged it
            model, message = None, _alert(texts.MODEL_UNAVAILABLE.format(reason=str(e)), "danger")
        return masts, model, options, value, message

    @app.callback(
        Output("period", "min_date_allowed"),
        Output("period", "max_date_allowed"),
        Output("period", "start_date"),
        Output("period", "end_date"),
        Output("period", "initial_visible_month"),
        Input("logger", "value"),
        State("masts", "data"),
        State("loaded", "data"),
    )
    def set_period(logger_value, masts, loaded):
        lo, hi, start, end, month = period_values(config, masts, logger_value)
        if (loaded and logger_value is not None and loaded.get(query.LOGGER) == logger_value
                and loaded.get(query.FROM) and loaded.get(query.TO)):
            start, end, month = loaded[query.FROM], loaded[query.TO], loaded[query.TO]
        return lo, hi, start, end, month

    @app.callback(
        Output("tab-stores", "children"),
        Output("tab-stores-rev", "data"),
        Input("model", "data"),
    )
    def make_stores(model):
        return layout.tab_stores(model), (model or {}).get("station")

    @app.callback(
        Output("url-query", "data"),
        Input("loaded", "data"),
        Input("tabs", "value"),
        State("model", "data"),
    )
    def url_query(loaded, scope, model):
        q = address_query(loaded, scope, model)
        return no_update if q is None else q

    app.clientside_callback(
        REPLACE_JS,
        Output("url-written", "data"),
        Input("url-query", "data"),
        prevent_initial_call=True,
    )

    if config.load_button:
        register_load(app, client, config)
    else:
        register_live(app, client, config)

    if config.station_header:       # follows ``model``: the loaded station (cards/header.py)
        header.register(app, with_map=bool(map_token(config)))

    page = PageContext(client=client, url_prefix=config.url_prefix,
                       download_budget_s=config.download_budget_s, config=config)
    data.register(app, page, tabs.card)
    for module in tabs.all_card_modules():
        module.register(app, page)


def register_live(app, client, config: PageConfig):
    """The tabs follow the controls (no Load button; nuki v3), and ``loaded`` follows them."""

    @app.callback(
        Output("tabs", "children"),
        Output("tabs", "value"),
        Output("tabs-note", "children"),
        Input("model", "data"),
        Input("logger", "value"),
        State("tabs", "value"),
        State("loaded", "data"),
    )
    def set_tabs(model, logger_value, current, loaded):
        items = tabs.tab_items(model, logger_value)
        note = texts.TABS_DISABLED if any(it["disabled"] for it in items) else None
        return tab_children(items), pick_tab(items, current, wanted_tab(loaded, model)), note

    @app.callback(
        Output("tab-content", "children"),
        Input("tabs", "value"),
        Input("tab-stores-rev", "data"),        # after make_stores: the stores exist
        Input("logger", "value"),
        Input("period", "start_date"),
        Input("period", "end_date"),
        Input("resolution", "value"),
        State("model", "data"),
    )
    def show_tab(scope, _stores, logger_value, start, end, resolution, model):
        return tab_content(model, scope, logger_value, start, end, resolution, config.tabs_empty)

    @app.callback(
        Output("loaded", "data", allow_duplicate=True),
        Input("mast", "value"),
        Input("logger", "value"),
        Input("period", "start_date"),
        Input("period", "end_date"),
        Input("resolution", "value"),
        State("masts", "data"),
        State("loaded", "data"),
        prevent_initial_call=True,
    )
    def track_controls(mast_name, logger_value, start, end, resolution, masts, loaded):
        state = control_state(masts, mast_name, logger_value, start, end, resolution)
        if state is None or logger_value is None or query.same_load(state, loaded):
            return no_update
        return state


def register_load(app, client, config: PageConfig):
    """The tabs show ``loaded``, set by the Load button through the query (PageConfig.load_button)."""

    @app.callback(
        Output("url", "search"),
        Input("load", "n_clicks"),
        State("mast", "value"),
        State("logger", "value"),
        State("period", "start_date"),
        State("period", "end_date"),
        State("resolution", "value"),
        State("masts", "data"),
        State("loaded", "data"),
        State("tabs", "value"),
        State("model", "data"),
        prevent_initial_call=True,
    )
    def press_load(_clicks, mast_name, logger_value, start, end, resolution, masts, loaded, scope, model):
        state = control_state(masts, mast_name, logger_value, start, end, resolution)
        q = load_query(state, loaded, scope, model)
        return no_update if q is None else q

    @app.callback(
        Output("model", "data", allow_duplicate=True),
        Output("masts-message", "children", allow_duplicate=True),
        Input("loaded", "data"),
        State("model", "data"),
        prevent_initial_call=True,
    )
    def load_model(loaded, model):
        st = (loaded or {}).get(query.ST)
        if st == model_station(model):      # also None and None: nothing loaded
            return no_update, no_update
        if st is None:
            return None, no_update
        try:
            return client.station_model(st), no_update
        except api_client.ApiError as e:        # the client logged it
            return None, _alert(texts.MODEL_UNAVAILABLE.format(reason=str(e)), "danger")

    @app.callback(
        Output("tabs", "children"),
        Output("tabs", "value"),
        Output("tabs-note", "children"),
        Input("model", "data"),
        Input("loaded", "data"),
        State("tabs", "value"),
    )
    def set_tabs(model, loaded, current):
        if model and (loaded or {}).get(query.ST) != model_station(model):
            return no_update, no_update, no_update      # load_model has not answered yet
        items = tabs.tab_items(model, (loaded or {}).get(query.LOGGER))
        note = texts.TABS_DISABLED if any(it["disabled"] for it in items) else None
        return tab_children(items), pick_tab(items, wanted_tab(loaded, model), current), note

    @app.callback(
        Output("tab-content", "children"),
        Input("tabs", "value"),
        Input("tab-stores-rev", "data"),        # after make_stores: the stores exist
        Input("loaded", "data"),
        State("model", "data"),
    )
    def show_tab(scope, _stores, loaded, model):
        if not loaded or model_station(model) != loaded.get(query.ST):
            if model and loaded:
                return no_update        # load_model has not answered yet
            return config.tabs_empty
        return tab_content(model, scope, loaded[query.LOGGER], loaded[query.FROM], loaded[query.TO],
                           loaded[query.RES], config.tabs_empty)

    @app.callback(
        Output("load-note", "children"),
        Input("mast", "value"),
        Input("logger", "value"),
        Input("period", "start_date"),
        Input("period", "end_date"),
        Input("resolution", "value"),
        Input("loaded", "data"),
        State("masts", "data"),
    )
    def settings_note(mast_name, logger_value, start, end, resolution, loaded, masts):
        if not loaded:
            return None
        state = control_state(masts, mast_name, logger_value, start, end, resolution)
        return None if query.same_load(state, loaded) else texts.SETTINGS_CHANGED
