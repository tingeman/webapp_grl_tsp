"""The tab page at /app/tsp/ (apps/tsp/tabs_page.py) in a "browser", for test_tabs_page.py: the
page's properties and the server callbacks a change runs, in dependency order, with the tab's
clientside gate and loader (core/tabpage/cards/data.py), against the fake API
(tests/tsp/fake_api.py).

The same emulation as nuki's tests of the shared tab page (tests/nuki/unit/test_v3_load.py
``Page.settle``, test_v3_borehole.py ``BoreholeCase``), for PageConfig.load_button (tsp's page):
nuki's test modules cannot be imported here (they need nuki's settings). Only the server
callbacks of the page and the tab's gate and loader run; the clientside drawing, the cards'
own loads (the trumpet's) and the browser's history are not emulated (``REPLACE_JS`` writes
the address bar: here ``url-query.data`` is what it would write).

    page = TabPage(api, MDB_API_MAX_PARALLEL=2)    # a new server (app.create_server) on the fake API
    page.visit("?n=qaa2017-03")    # the page loads with this query (or the query changes)
    page.set("mast.value", "QAA2017-03")           # the user sets a control / opens a tab
    page.press()                   # the Load button: the query it writes (None: nothing)
    page.props["tabs.value"], page.fetches, page.measurement_requests()
"""
import json
import time

from dash import no_update

import support

from core.tabpage.cards import data

PERIOD_PROPS = ("min_date_allowed", "max_date_allowed", "start_date", "end_date", "initial_visible_month")
CONTROLS = ("mast.value", "logger.value", "period.start_date", "period.end_date", "resolution.value")

# (name, inputs, outputs, state) of the page's server callbacks with the Load button, in
# dependency order (core/tabpage/callbacks.py register, register_load)
CALLBACKS = (
    ("load_masts", ("url.pathname", "url.search"),
     ("masts.data", "mast.options", "mast.value", "masts-message.children", "loaded.data",
      "resolution.value", "link-note.children"), ()),
    ("clear_link_note", ("mast.value",), ("link-note.children",), ("loaded.data",)),
    ("fill_mast", ("mast.value",),
     ("masts.data", "model.data", "logger.options", "logger.value", "masts-message.children"),
     ("masts.data", "loaded.data")),
    ("set_period", ("logger.value",), tuple("period." + p for p in PERIOD_PROPS), ("masts.data", "loaded.data")),
    ("load_model", ("loaded.data",), ("model.data", "masts-message.children"), ("model.data",)),
    ("make_stores", ("model.data",), ("tab-stores.children", "tab-stores-rev.data"), ()),
    ("set_tabs", ("model.data", "loaded.data"), ("tabs.children", "tabs.value", "tabs-note.children"),
     ("tabs.value",)),
    ("show_tab", ("tabs.value", "tab-stores-rev.data", "loaded.data"), ("tab-content.children",), ("model.data",)),
    ("settings_note", CONTROLS + ("loaded.data",), ("load-note.children",), ("masts.data",)),
    ("url_query", ("loaded.data", "tabs.value"), ("url-query.data",), ("model.data",)),
)


def sid(i) -> str:
    """Dash's string form of a component id (the keys of a callback response)."""
    return i if isinstance(i, str) else json.dumps(i, sort_keys=True, separators=(",", ":"))


def components(node):
    """All components of a Dash layout JSON, depth first."""
    if isinstance(node, list):
        for item in node:
            yield from components(item)
    elif isinstance(node, dict):
        if "props" in node:
            yield node
            for value in node["props"].values():
                yield from components(value)
        else:
            for value in node.values():
                yield from components(value)


def text_of(node) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return " ".join(t for t in (text_of(n) for n in node) if t)
    if isinstance(node, dict):
        return text_of(node.get("props", {}).get("children"))
    return ""


class TabPage:
    def __init__(self, api, **env):
        import app as app_module
        self.api = api
        self.prefix = app_module.URL_PREFIX
        self.server, self.v1, self.dash = app_module.create_server(support.settings(support.api_url(api), **env))
        self.http = self.server.test_client()
        self.props = {"url.pathname": self.prefix, "url.search": "", "resolution.value": "daily",
                      "tabs.value": None}
        self.key_state = {}         # scope -> the key store's data (as the browser keeps it)
        self.stores = {}            # scope -> the data store's data
        self.tab_requests = {}      # scope -> the tab's request (the request store, as shown)
        self.fetches = []           # the scopes of the loader calls that fetched (a new load)
        self.calls = []             # the server callbacks run, in order

    # ---- one server callback ----

    def post(self, name, outputs, inputs, state=()):
        """POST the server callback named ``name`` with concrete ids: outputs [(id, prop)],
        inputs/state [(id, prop, value)]. Returns the response {id string: {prop: value}}."""
        key = next(k for k, cb in self.dash.callback_map.items()
                   if getattr(cb.get("callback"), "__name__", None) == name)
        payload = {
            "output": key,
            "outputs": ([{"id": i, "property": p} for i, p in outputs] if len(outputs) > 1
                        else {"id": outputs[0][0], "property": outputs[0][1]}),
            "inputs": [{"id": i, "property": p, "value": v} for i, p, v in inputs],
            "changedPropIds": [f"{sid(inputs[0][0])}.{inputs[0][1]}"],
            "state": [{"id": i, "property": p, "value": v} for i, p, v in state],
        }
        r = self.http.post(self.prefix + "_dash-update-component", json=payload)
        if r.status_code == 204:
            return {}
        if r.status_code != 200:
            raise AssertionError(f"{name}: HTTP {r.status_code}: {r.get_data(as_text=True)[:800]}")
        return r.get_json()["response"]

    def call_cb(self, name, outputs, inputs, state=()):
        """POST the callback ``name`` with the current values of ``inputs`` and ``state``
        ("id.prop"); keeps the outputs in ``self.props``. Returns the changed "id.prop"."""
        def triple(key):
            i, p = key.rsplit(".", 1)
            return i, p, self.props.get(key)
        self.calls.append(name)
        r = self.post(name, [tuple(o.rsplit(".", 1)) for o in outputs], [triple(k) for k in inputs],
                      state=[triple(k) for k in state])
        changed = set()
        for i, props in r.items():
            for p, value in props.items():
                key = f"{i}.{p.split('@')[0]}"
                self.props[key] = value
                changed.add(key)
        return changed

    # ---- the tab's data: the clientside gate, then the loader ----

    def request_of(self, content, scope):
        found = [c["props"]["data"] for c in components(content) if c["props"].get("id") == data.request_id(scope)]
        return found[0] if found else None

    def gate(self, req, scope):
        go, key = data.gate(req, self.key_state.get(scope), time.time() * 1000)
        if key is not no_update:
            self.key_state[scope] = key
        return None if go is no_update else go

    def run_loader(self, go, scope):
        outs = [(data.status_id(scope, p), "children") for p in ("message", "heading", "info")]
        outs += [(data.store_id(scope), "data"), (data.key_id(scope), "data")]
        r = self.post("load_tab", outs, [(data.load_id(scope), "data", go)],
                      state=[(data.key_id(scope), "data", self.key_state.get(scope))])
        store = r.get(sid(data.store_id(scope)), {}).get("data")
        if store is not None:
            self.stores[scope] = store
        key = r.get(sid(data.key_id(scope)), {}).get("data")
        if isinstance(key, dict) and "__dash_patch_update" not in key:
            self.key_state[scope] = key
        elif isinstance(key, dict):         # a Patch ("Assign" operations)
            state = self.key_state.setdefault(scope, {}) or {}
            for op in key["operations"]:
                node = state
                for k in op["location"][:-1]:
                    node = node.setdefault(k, {})
                node[op["location"][-1]] = op["params"]["value"]
            self.key_state[scope] = state
        return r

    def tab_load(self, content):
        """The new tab content's request through the gate and the loader (as the browser)."""
        scope = self.props.get("tabs.value")
        req = self.request_of(content, scope) if scope is not None else None
        if req is None:
            return
        self.tab_requests[scope] = req
        go = self.gate(req, scope)
        if go is None:
            return
        r = self.run_loader(go, scope)
        if sid(data.store_id(scope)) in r and self.stores.get(scope, {}).get("parts") is not None:
            if "rev" in r[sid(data.store_id(scope))]["data"]:
                self.fetches.append(scope)

    # ---- the renderer: run what a change triggers, upstream first ----

    def settle(self, changed):
        changed = set(changed)
        for name, inputs, outputs, state in CALLBACKS:
            if not changed & set(inputs):
                continue
            new = self.call_cb(name, outputs, inputs, state)
            if name == "make_stores" and "tab-stores-rev.data" in new:
                self.key_state, self.stores = {}, {}        # new, empty stores
            if name == "show_tab" and "tab-content.children" in new:
                self.tab_load(self.props["tab-content.children"])
            changed |= new

    # ---- the user ----

    def visit(self, search=""):
        """The page loads with this query (or the query changes: back/forward, a Load)."""
        self.props["url.search"] = search
        self.settle({"url.pathname", "url.search"})
        return self

    def set(self, key, value):
        """The user sets a control ("mast.value", ...) or opens a tab ("tabs.value")."""
        self.props[key] = value
        self.settle({key})
        return self

    def press(self):
        """The Load button: returns the query it writes (None: nothing), and lets the browser
        follow it (dcc.Location pushes it; its search changes)."""
        self.props["load.n_clicks"] = (self.props.get("load.n_clicks") or 0) + 1
        changed = self.call_cb("press_load", ("url.search",), ("load.n_clicks",),
                               ("mast.value", "logger.value", "period.start_date", "period.end_date",
                                "resolution.value", "masts.data", "loaded.data", "tabs.value", "model.data"))
        if "url.search" not in changed:
            return None
        self.settle(changed)
        return self.props["url.search"]

    # ---- what the page shows ----

    def measurement_requests(self, kind=""):
        return [p for path, p in self.api.requests if "/measurements/" + kind in path]

    def controls(self):
        return tuple(self.props.get(k) for k in CONTROLS)

    def tab_labels(self):
        return [c["props"]["value"] for c in self.props.get("tabs.children") or []]

    def link_note(self):
        return text_of(self.props.get("link-note.children")) or None
