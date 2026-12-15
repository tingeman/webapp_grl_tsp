"""Callbacks of the tab page (nuki's v3 page, docs/archive/PLAN_v3-layout_COMPLETE.md, T3; in
core/tabpage/ since PLAN_tsp-tabs T2).

``register(app, client, config)`` attaches them with ``app.callback`` to the page's Dash
instance only (never the global ``dash.callback``: see core/tabpage/__init__.py), then lets
every card module (``tabs.all_card_modules()``) register its own. The control callbacks reuse
the shared bodies (``core.mdb.controls.mast_list``, ``mast_with_loggers``, ``period_values``,
``logger_options``), with the station list and entry of the PageConfig (``catalogue``,
``entry``).

Data flow:

1. Page load (``url``): the station list (PageConfig.catalogue; nuki: the mast list, v1
   metadata, cached) into ``masts``, the first one selected when PageConfig.preselect_station
   (else none: nothing below happens until the user picks one).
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
"""
from __future__ import annotations

import logging

import dash_bootstrap_components as dbc
from dash import Input, Output, State, dcc

from core.mdb import api_client
from core.mdb import controls

from . import layout, tabs, texts
from .cards import PageContext, compare, data
from .pageconfig import PageConfig

logger = logging.getLogger("core.tabpage")


def _alert(text: str, color: str):
    return dbc.Alert(text, color=color, className="nuki-alert mb-3", dismissable=False)


def default_logger_value(mast) -> str | None:
    """The v3 default of the logger dropdown: "All loggers" for a mast with 2 or more
    loggers, else its one logger (None without loggers)."""
    loggers = (mast or {}).get("loggers") or []
    if len(loggers) >= 2:
        return controls.all_value(mast["name"])
    return loggers[0]["value"] if loggers else None


def station_of(mast) -> str | None:
    idents = (mast or {}).get("station_identifiers") or []
    return idents[0] if idents else None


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


def register(app, client: api_client.Client, config: PageConfig):
    """Register the page's callbacks on ``app`` (the page's Dash instance), using ``client``
    and ``config`` (a PageConfig), and those of its cards."""

    @app.callback(
        Output("masts", "data"),
        Output("mast", "options"),
        Output("mast", "value"),
        Output("masts-message", "children"),
        Input("url", "pathname"),
    )
    def load_masts(_pathname):
        masts, options, value, message = controls.mast_list(client, config.catalogue)
        return masts, options, value if config.preselect_station else None, message

    @app.callback(
        Output("masts", "data", allow_duplicate=True),
        Output("model", "data"),
        Output("logger", "options"),
        Output("logger", "value"),
        Output("masts-message", "children", allow_duplicate=True),
        Input("mast", "value"),
        State("masts", "data"),
        prevent_initial_call=True,
    )
    def fill_mast(mast_name, masts):
        mast, masts, message = controls.mast_with_loggers(client, mast_name, masts, config.entry)
        if mast is None:
            return masts, None, [], None, message
        try:
            model = client.station_model(station_of(mast))
        except api_client.ApiError as e:        # the client logged it
            model, message = None, _alert(texts.MODEL_UNAVAILABLE.format(reason=str(e)), "danger")
        return masts, model, controls.logger_options(mast), default_logger_value(mast), message

    @app.callback(
        Output("period", "min_date_allowed"),
        Output("period", "max_date_allowed"),
        Output("period", "start_date"),
        Output("period", "end_date"),
        Output("period", "initial_visible_month"),
        Input("logger", "value"),
        State("masts", "data"),
    )
    def set_period(logger_value, masts):
        return controls.period_values(masts, logger_value)

    @app.callback(
        Output("tab-stores", "children"),
        Output("tab-stores-rev", "data"),
        Input("model", "data"),
    )
    def make_stores(model):
        return layout.tab_stores(model), (model or {}).get("station")

    @app.callback(
        Output("tabs", "children"),
        Output("tabs", "value"),
        Output("tabs-note", "children"),
        Input("model", "data"),
        Input("logger", "value"),
        State("tabs", "value"),
    )
    def set_tabs(model, logger_value, current):
        items = tabs.tab_items(model, logger_value)
        note = texts.TABS_DISABLED if any(it["disabled"] for it in items) else None
        return tab_children(items), tabs.active_tab(items, current), note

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

    page = PageContext(client=client, url_prefix=config.url_prefix,
                       download_budget_s=config.download_budget_s, config=config)
    data.register(app, page, tabs.card)
    for module in tabs.all_card_modules():
        module.register(app, page)

