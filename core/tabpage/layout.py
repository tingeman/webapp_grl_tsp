"""Layout of the tab page (nuki's v3 page, docs/archive/PLAN_v3-layout_COMPLETE.md, T3; in core/tabpage/
since PLAN_tsp-tabs T2, its own texts from the app's PageConfig). Like nuki's v2 layout it makes
no API call: the station list, the station model and the tabs are filled by callbacks after the
page has loaded, so GET <prefix> never depends on the API.

Component ids (string ids are the page's; the cards' ids are dicts, see cards/__init__.py):

    url              page location (refresh=False); its first render loads the mast catalogue,
                     and its query (core/tabpage/query.py) is the loaded state: on page load
                     and on each change (back/forward, a Load) it sets the controls and the
                     ``loaded`` store (callbacks.py)
    loaded           dcc.Store: the parsed and completed query (query.LOAD_KEYS, "mast" the
                     station dropdown's entry, "in" the tab it asks for), or None. With
                     PageConfig.load_button the tabs load from it; without, it follows the
                     controls
    url-query        dcc.Store: the query the address bar should show (the loaded state and
                     the open tab); a clientside callback writes it with
                     history.replaceState (no history entry, no callback)
    url-written      dcc.Store: the clientside writer's output (the query it wrote)
    masts            dcc.Store: the mast list, a mast with its "loggers" once chosen (as v2)
    model            dcc.Store: the chosen mast's station model (api_client.station_model)
    tab-stores       holds three dcc.Stores per tab, ids tabs.store_id(scope),
                     tabs.key_id(scope) and cards.data.load_id(scope), plus the stores of
                     cards with their own data (a borehole tab: the trumpet's four,
                     cards/trumpet.py), made anew for each station model (the per-tab
                     data cache, cards/data.py)
    tab-stores-rev   dcc.Store: set with tab-stores (the station), so the tab content is
                     built after the new stores exist
    banner           the "under construction" note (core.mdb.layout.banner), with a link to
                     the other layout (PageConfig.banner; left out when None)
    masts-message    problem with the mast list, the mast's loggers or its station model
    link-note        a link (?st=, ?in=, ?n=) that selects nothing or another station than it
                     names (core/tabpage/links.py, texts.LINK_*)
    mast, logger, period, resolution   the controls (core.mdb.layout.controls, the station
                     label from PageConfig); the logger's default here is "All loggers" when
                     the mast has 2 or more
    load             the Load button (PageConfig.load_button only): writes the controls into
                     the query (one history entry)
    load-note        above the tabs (PageConfig.load_button only): the controls differ from
                     the loaded state (texts.SETTINGS_CHANGED)
    station-header   at the top of the tabs' box (PageConfig.station_header only): the loaded
                     station's name, coordinates, description slot and, with a map token, its
                     map (station-name, station-coords, station-description, station-map-col,
                     station-map and the map's stores: cards/header.py)
    tabs             dcc.Tabs: one tab per installation, then Recording devices (value: the
                     tab's scope, tabs.py); children only labels, the content is tab-content
    tabs-note        why some tabs are greyed out (a single logger is selected)
    tab-content      the active tab's header and cards (built by a callback: lazy); cards
                     full width, or side by side on wide windows (``tabs.card_rows``)
    station-cards    the station-level cards below the tabs (the download, T9)
    footer-link-<n>  the footer's links (PageConfig.footer_links; tsp: its previous version)
"""
from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from core.mdb import layout as mdb_layout

from . import tabs, texts
from .cards import data
from .cards import header as header_card
from .pageconfig import map_token


def banner(config):
    """The banner of PageConfig.banner ((link text, url)), or None."""
    if not config.banner:
        return None
    link_text, url = config.banner
    return mdb_layout.banner(link_text, url)


def tab_section(empty: str = texts.TABS_EMPTY, load_button: bool = False, station_header=None):
    """The tabs' box: ``station_header`` (the station header, cards/header.py; left out when
    None), the settings note (load_button), the tabs and the tab content."""
    note = [html.Div(id="load-note", className="nuki-info mb-2")] if load_button else []
    top = [station_header] if station_header is not None else []
    return dbc.Card(dbc.CardBody(top + note + [
        dcc.Tabs(id="tabs", value=None, children=[], className="nuki-v3-tabs"),
        html.Div(id="tabs-note", className="nuki-info mt-2"),
        # the spinner for building the tab content only: Dash's Loading also reacts to its
        # descendants' callbacks, which would blank the whole tab during a load, a pick or a
        # zoom (they have their own spinners: the tab status, the graphs)
        dcc.Loading(html.Div(empty, id="tab-content", className="nuki-v3-tab-content mt-3"),
                    type="circle", delay_show=300, target_components={"tab-content": "children"}),
    ]), className="nuki-card mb-3")


def station_cards():
    return html.Div([tabs.card(name).layout(tabs.STATION, tabs.tab_context(None, tabs.STATION, None))
                     for name in tabs.card_names(tabs.STATION)], id="station-cards")


def _date(value) -> str:
    return str(value)[:10] if value else texts.TAB_DATE_UNKNOWN


def tab_header(tab):
    """The header of a tab's content: its label, the installation's dates, and a note when
    the selected logger recorded nothing there."""
    inst = tab.installation
    if inst is None:        # Recording devices
        return html.Div([html.H2(texts.TAB_DEVICES, className="nuki-heading"),
                         html.P(texts.TAB_DEVICES_INTRO, className="nuki-info")])
    lines = []
    if inst.get("decommissioned_at"):
        lines.append(texts.TAB_DECOMMISSIONED.format(start=_date(inst.get("commissioned_at")),
                                                     end=_date(inst.get("decommissioned_at"))))
    elif inst.get("commissioned_at"):
        lines.append(texts.TAB_COMMISSIONED.format(start=_date(inst["commissioned_at"])))
    children = [html.H2(texts.TAB_LABEL.format(label=inst.get("label") or inst["identifier"],
                                               kind=tabs.kind_label(inst.get("kind"))),
                        className="nuki-heading")]
    if lines:
        children.append(html.P(" ".join(lines), id="tab-dates", className="nuki-info"))
    if tab.disabled:
        children.append(dbc.Alert(texts.TAB_NOT_RECORDED, id="tab-not-recorded", color="secondary",
                                  className="nuki-alert mb-3"))
    return html.Div(children)


def card_row(cards: list):
    """A row of cards side by side on wide windows (``tabs.ROW_COL``), stacked below; the cards'
    tops aligned, their heights their own."""
    return dbc.Row([dbc.Col(c, **tabs.ROW_COL) for c in cards], className="gx-3 align-items-start nuki-v3-card-row")


def tab_content(model, scope, logger_value, status=None, empty: str = texts.TABS_EMPTY):
    """The content of one tab: header, ``status`` (the tab's data request and status, see
    cards/data.py; left out when None or when the tab is disabled) and cards (none when the
    tab is disabled), in the rows of ``tabs.card_rows``; ``empty`` (PageConfig.tabs_empty)
    without such a tab."""
    tab = tabs.tab_context(model, scope, logger_value)
    if tab.installation is None and scope != tabs.DEVICES:
        return empty
    children = [tab_header(tab)]
    if not tab.disabled:
        if status is not None:
            children.append(status)
        for row in tabs.card_rows(scope, tab.kind):
            cards = [tabs.card(name).layout(scope, tab) for name in row]
            children.append(cards[0] if len(cards) == 1 else card_row(cards))
    return html.Div(children, className="nuki-v3-tab")


def tab_stores(model):
    """The empty stores of each tab of the station model: its data store (tabs.store_id), its
    key store (tabs.key_id) and its load store (data.load_id), see cards/data.py; then
    those of its cards that have stores of their own (``tab_stores(scope)`` of the card
    module: the trumpet's, cards/trumpet.py)."""
    out = []
    for it in tabs.tab_items(model, None):
        scope = it["scope"]
        out += [dcc.Store(id=tabs.store_id(scope), data=None), dcc.Store(id=tabs.key_id(scope), data=None),
                dcc.Store(id=data.load_id(scope), data=None)]
        for name in tabs.card_names(scope, (it["installation"] or {}).get("kind")):
            module = tabs.card(name)
            if hasattr(module, "tab_stores"):
                out += module.tab_stores(scope)
    return out


def header(config):
    """The page header: PageConfig.title, then its badge (left out when None) and subtitle."""
    badge = ([dbc.Badge(config.badge, color="warning", className="text-dark me-2")]
             if config.badge is not None else [])
    return html.Header(dbc.Container([
        html.H1(config.title, className="nuki-title"),
        html.Div(badge + [html.Span(config.subtitle, className="nuki-subtitle")]),
    ], fluid="xl"), className="nuki-header")


def build(config):
    """The page, with the texts, banner and station label of ``config`` (a PageConfig)."""
    top = banner(config)
    return html.Div([
        dcc.Location(id="url", refresh=False),
        dcc.Store(id="masts"),
        dcc.Store(id="model"),
        dcc.Store(id="loaded"),
        dcc.Store(id="url-query"),
        dcc.Store(id="url-written"),
        html.Div(id="tab-stores"),
        dcc.Store(id="tab-stores-rev"),
        header(config),
        dbc.Container([
            *([top] if top is not None else []),
            html.Div(id="masts-message"),
            html.Div(id="link-note"),
            mdb_layout.controls(config.station_label, config.station_placeholder, config.load_button),
            tab_section(config.tabs_empty, config.load_button,
                        header_card.layout(map_token(config)) if config.station_header else None),
            station_cards(),
            footer(config),
        ], fluid="xl", className="nuki-main"),
    ])


def footer(config):
    """The footer: PageConfig.footer, then its footer_links (ids ``footer-link-<n>``)."""
    if not config.footer_links:
        return html.Footer(config.footer, className="nuki-footer")
    children = [config.footer] if config.footer else []
    for n, (text, url) in enumerate(config.footer_links):
        if children:
            children.append(" ")
        children.append(html.A(text, href=url, id=f"footer-link-{n}"))
    return html.Footer(children, className="nuki-footer")
