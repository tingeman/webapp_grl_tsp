"""Unit tests of the Load button and the page's query as the loaded state (core/tabpage/,
PLAN_tsp-tabs T3), on the stub monitoring_db API (tests/nuki/fake_api.py), counting its
requests:

- with PageConfig.load_button (the tsp page's behaviour; here nuki's v3 config with
  load_button=True and nothing preselected): no measurement request before Load; Load writes
  the query and loads the open tab once; another tab loads on its first visit and writes
  ``in``; a control change after a load shows the note and fetches nothing; Load with the
  same settings fetches nothing; a link loads once without a press; back/forward set the
  controls and load; no loop (only the Load button writes the query);
- without it (nuki v3 as it is): the tabs follow the controls as before, the query follows
  them (written without a history entry) and a link (``?st=``) selects and loads.

The browser's part (the Dash renderer running the callbacks a changed property triggers, in
dependency order; the clientside gate and loader of the tab) is emulated by ``Page.settle``
over the server callbacks of the page, as test_v3_borehole.py does for one tab. The fixture
data is described in tests/nuki/fixtures/make_fixtures.py. Each test's docstring is its name
in the test output ("unit: v3_load: <docstring>")."""
import dataclasses
import json
import unittest

import plotly
from flask import Flask

from test_v3_borehole import BoreholeCase, sid  # noqa: E402
from test_v3_page import ALL_M9, CAMPBELL_M9, M9, MAST_M9, TEKBOX_M9, components, text_of  # noqa: E402

import core.tabpage  # noqa: E402
import v3  # noqa: E402
from core.tabpage import callbacks, query, tabs, texts  # noqa: E402
from core.tabpage.cards import data  # noqa: E402

P = v3.URL_PREFIX
M6 = "NUKI-SIS-M6"
PERIOD = ("2024-10-14", "2026-09-23")       # All loggers of Mast 9
LOAD_M9 = "?st=NUKI-SIS-M9&logger=all:NUKI-SIS-M9&from=2024-10-14&to=2026-09-23&res=daily"
PERIOD_PROPS = ("min_date_allowed", "max_date_allowed", "start_date", "end_date", "initial_visible_month")
CONTROLS = ("mast.value", "logger.value", "period.start_date", "period.end_date", "resolution.value")


class Page(BoreholeCase):
    """The page in a browser: its properties (``self.props``, "id.prop" -> value) and the
    server callbacks that a change runs (``settle``), with the tab's gate and loader."""

    LOAD_BUTTON = True

    def setUp(self):
        super().setUp()
        if self.LOAD_BUTTON:
            cfg = dataclasses.replace(v3.CONFIG, load_button=True, preselect_station=False)
            self.dash = core.tabpage.create_app(Flask("v3loadtest"), self.client, cfg)
        else:
            self.dash = v3.create_app(Flask("v3livetest"), client=self.client)
        self.http = self.dash.server.test_client()
        self.props = {"url.pathname": P, "url.search": "", "resolution.value": "daily", "tabs.value": None}
        self.fetches = []       # the scopes of the loader calls that fetched (a new load)
        self.calls = []         # the server callbacks run, in order

    # ---- one server callback ----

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

    def tab_load(self, content):
        """The new tab content's request through the gate and the loader (as the browser)."""
        scope = self.props.get("tabs.value")
        req = self.request_of(content, scope) if scope is not None else None
        if req is None:
            return
        self.tab_requests[scope] = req
        r = self.load(req, scope)
        if sid(data.store_id(scope)) in r and self.stores.get(scope, {}).get("parts") is not None:
            if "rev" in r[sid(data.store_id(scope))]["data"]:
                self.fetches.append(scope)

    # ---- the renderer: run what a change triggers, upstream first ----

    def callbacks(self):
        """(name, inputs, outputs, state) of the page's server callbacks, in dependency order."""
        load = self.LOAD_BUTTON
        out = [
            ("load_masts", ("url.pathname", "url.search"),
             ("masts.data", "mast.options", "mast.value", "masts-message.children", "loaded.data",
              "resolution.value", "link-note.children"), ()),
            ("clear_link_note", ("mast.value",), ("link-note.children",), ("loaded.data",)),
            ("fill_mast", ("mast.value",),
             ("masts.data", "model.data", "logger.options", "logger.value", "masts-message.children"),
             ("masts.data", "loaded.data")),
            ("set_period", ("logger.value",), tuple("period." + p for p in PERIOD_PROPS),
             ("masts.data", "loaded.data")),
        ]
        if load:
            out.append(("load_model", ("loaded.data",), ("model.data", "masts-message.children"), ("model.data",)))
        else:
            out.append(("track_controls", CONTROLS, ("loaded.data",), ("masts.data", "loaded.data")))
        out.append(("make_stores", ("model.data",), ("tab-stores.children", "tab-stores-rev.data"), ()))
        if load:
            out += [
                ("set_tabs", ("model.data", "loaded.data"), ("tabs.children", "tabs.value", "tabs-note.children"),
                 ("tabs.value",)),
                ("show_tab", ("tabs.value", "tab-stores-rev.data", "loaded.data"), ("tab-content.children",),
                 ("model.data",)),
                ("settings_note", CONTROLS + ("loaded.data",), ("load-note.children",), ("masts.data",)),
            ]
        else:
            out += [
                ("set_tabs", ("model.data", "logger.value"), ("tabs.children", "tabs.value", "tabs-note.children"),
                 ("tabs.value", "loaded.data")),
                ("show_tab", ("tabs.value", "tab-stores-rev.data") + CONTROLS[1:], ("tab-content.children",),
                 ("model.data",)),
            ]
        out.append(("url_query", ("loaded.data", "tabs.value"), ("url-query.data",), ("model.data",)))
        return out

    def settle(self, changed):
        """Run the callbacks whose inputs changed (and those their outputs trigger), each once,
        upstream first, as the renderer does."""
        changed = set(changed)
        for name, inputs, outputs, state in self.callbacks():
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

    def set(self, key, value):
        """The user sets a control ("mast.value", ...) or opens a tab ("tabs.value")."""
        self.props[key] = value
        self.settle({key})

    def press(self):
        """The Load button: returns the query it writes (None: nothing), and lets the
        browser follow it (dcc.Location pushes it; its search changes)."""
        self.props["load.n_clicks"] = (self.props.get("load.n_clicks") or 0) + 1
        changed = self.call_cb("press_load", ("url.search",), ("load.n_clicks",),
                           ("mast.value", "logger.value", "period.start_date", "period.end_date",
                            "resolution.value", "masts.data", "loaded.data", "tabs.value", "model.data"))
        if "url.search" not in changed:
            return None
        self.settle(changed)
        return self.props["url.search"]

    # ---- what the page shows ----

    def measurement_requests(self):
        return [p for path, p in self.server.requests if "/measurements/" in path]

    def controls(self):
        return tuple(self.props.get(k) for k in CONTROLS)

    def tab_labels(self):
        return [c["props"]["value"] for c in self.props.get("tabs.children") or []]

    def note(self):
        return self.props.get("load-note.children")

    def deps(self):
        return self.http.get(P + "_dash-dependencies").get_json()


# ---- with the Load button ----------------------------------------------------------------------

class LoadButtonTest(Page):
    def test_layout(self):
        """with load_button: a Load button in the controls and the settings note above the tabs; nuki's v3 page has neither (and its controls row is unchanged)"""
        tree = json.loads(self.http.get(P + "_dash-layout").get_data(as_text=True))
        by_id = {c["props"].get("id"): c for c in components(tree) if isinstance(c["props"].get("id"), str)}
        self.assertEqual(by_id["load"]["type"], "Button")
        self.assertEqual(text_of(by_id["load"]), "Load")
        self.assertIn("load-note", by_id)
        for cid in ("loaded", "url-query", "url-written"):
            self.assertEqual(by_id[cid]["type"], "Store")
        self.assertIs(by_id["url"]["props"]["refresh"], False)
        nuki = v3.create_app(Flask("v3plain"), client=self.client)
        tree = json.loads(nuki.server.test_client().get(P + "_dash-layout").get_data(as_text=True))
        ids = {c["props"].get("id") for c in components(tree) if isinstance(c["props"].get("id"), str)}
        self.assertNotIn("load", ids)
        self.assertNotIn("load-note", ids)
        cols = [c for c in components(tree) if c["type"] == "Col" and any(
            isinstance(x, dict) and x.get("props", {}).get("id") in ("mast", "logger", "period")
            for x in c["props"]["children"])]
        self.assertEqual([c["props"]["xl"] for c in cols], [3, 4, 3])

    def test_nothing_before_load(self):
        """no measurement request before Load: the page opens with nothing selected; picking a station fills the logger list and the period but shows no tabs and loads nothing"""
        self.visit("")
        self.assertIsNone(self.props["mast.value"])
        self.assertIsNone(self.props["loaded.data"])
        self.set("mast.value", M9)
        self.assertEqual(self.props["logger.value"], ALL_M9)
        self.assertEqual((self.props["period.start_date"], self.props["period.end_date"]), PERIOD)
        self.assertEqual(self.tab_labels(), [])
        self.assertIsNone(self.props.get("model.data"))
        self.assertIsNone(self.note())
        self.assertEqual(self.measurement_requests(), [])
        self.assertEqual(self.fetches, [])
        self.assertIsNone(self.props.get("url-query.data"))

    def test_load(self):
        """Load: the controls into the query (st, logger, from, to, res), then the first tab loads once, with the same request as nuki v3 makes for these controls; the address bar gets in= of the open tab"""
        self.visit("")
        self.set("mast.value", M9)
        self.assertEqual(self.press(), LOAD_M9)
        self.assertEqual(self.props["loaded.data"], {"st": M9, "mast": M9, "logger": ALL_M9, "from": PERIOD[0],
                                                     "to": PERIOD[1], "res": "daily", "in": None})
        self.assertEqual(self.props["tabs.value"], "SIS2024-03")
        self.assertEqual(self.fetches, ["SIS2024-03"])
        made = self.measurement_requests()
        self.assertTrue(made)
        self.assertEqual({p.get("installation") for p in made}, {"SIS2024-03"})
        model = self.props["model.data"]
        live = json.loads(json.dumps(callbacks.tab_content(model, "SIS2024-03", ALL_M9, PERIOD[0], PERIOD[1],
                                                           "daily"), cls=plotly.utils.PlotlyJSONEncoder))
        self.assertEqual(self.tab_requests["SIS2024-03"], self.request_of(live, "SIS2024-03"))
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2024-03")
        self.assertIsNone(self.note())

    def test_second_tab(self):
        """after a Load another tab loads on its first visit (no press) and writes in=; Recording devices removes in=; back to the first tab: no request"""
        self.visit("")
        self.set("mast.value", M9)
        self.press()
        self.set("tabs.value", "SIS2026-02")
        self.assertEqual(self.fetches, ["SIS2024-03", "SIS2026-02"])
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2026-02")
        self.set("tabs.value", tabs.DEVICES)
        self.assertEqual(self.props["url-query.data"], LOAD_M9)
        n = len(self.measurement_requests())
        self.set("tabs.value", "SIS2024-03")
        self.assertEqual(len(self.measurement_requests()), n)
        self.assertEqual(self.fetches[-1], tabs.DEVICES)
        self.assertEqual(self.props["url.search"], LOAD_M9)     # tabs change no history entry

    def test_control_change_after_load(self):
        """a control changed after a Load: the note above the tabs, nothing fetched, the tabs keep the loaded station and data; setting it back removes the note"""
        self.visit("")
        self.set("mast.value", M9)
        self.press()
        n, m = len(self.server.requests), len(self.calls)
        self.set("logger.value", TEKBOX_M9)
        self.assertEqual(self.note(), texts.SETTINGS_CHANGED)
        self.set("resolution.value", "full")
        self.set("mast.value", M6)
        self.assertEqual(self.note(), texts.SETTINGS_CHANGED)
        self.assertEqual(self.props["model.data"]["station"], M9)
        self.assertEqual(self.tab_labels(), ["SIS2024-03", "SIS2026-02", MAST_M9, tabs.DEVICES])
        self.assertEqual([p for path, p in self.server.requests[n:] if "/measurements/" in path], [])
        self.assertEqual(self.fetches, ["SIS2024-03"])
        # back to the loaded station: its logger and period come back, Daily set by hand
        self.set("mast.value", M9)
        self.assertEqual(self.props["logger.value"], ALL_M9)
        self.set("resolution.value", "daily")
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertIsNone(self.note())
        for name in ("show_tab", "set_tabs", "load_model", "make_stores", "url_query"):
            self.assertNotIn(name, self.calls[m:])
        # the tab content never takes the controls
        show = next(d for d in self.deps() if d["output"] == "tab-content.children")
        self.assertEqual([(i["id"], i["property"]) for i in show["inputs"]],
                         [("tabs", "value"), ("tab-stores-rev", "data"), ("loaded", "data")])

    def test_load_unchanged(self):
        """Load with the loaded settings writes nothing and fetches nothing (also after changing a control and back)"""
        self.visit("")
        self.set("mast.value", M9)
        self.press()
        n = len(self.server.requests)
        self.assertIsNone(self.press())
        self.set("logger.value", TEKBOX_M9)
        self.set("logger.value", ALL_M9)
        self.assertIsNone(self.press())
        self.assertEqual([p for path, p in self.server.requests[n:] if "/measurements/" in path], [])
        self.assertEqual(self.fetches, ["SIS2024-03"])

    def test_load_keeps_tab(self):
        """a second Load of the same station (another logger, period, Full) keeps the open tab (in=), loads it once, and keeps the station's tab stores"""
        self.visit("")
        self.set("mast.value", M9)
        self.press()
        self.set("tabs.value", "SIS2026-02")
        self.set("logger.value", CAMPBELL_M9)
        self.set("resolution.value", "full")
        q = self.press()
        self.assertIn("logger=serial:NUKI-SIS-M9:12215", q)
        self.assertIn("res=full", q)
        self.assertTrue(q.endswith("&in=SIS2026-02"))
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")
        self.assertEqual(self.fetches, ["SIS2024-03", "SIS2026-02", "SIS2026-02"])
        self.assertEqual(self.calls.count("make_stores"), 1)
        self.assertEqual(self.tab_requests["SIS2026-02"]["mode"], "full")
        self.assertIsNone(self.note())

    def test_link(self):
        """a page load with ?st= (and in=) sets the controls and loads that tab once, without a press; the address bar then shows the full form"""
        self.visit("?st=NUKI-SIS-M9&in=SIS2026-02")
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")
        self.assertEqual(self.fetches, ["SIS2026-02"])
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2026-02")
        self.assertNotIn("press_load", self.calls)
        self.assertIsNone(self.note())

    def test_link_all_parts(self):
        """a link with logger, from, to and res: the controls show them, the tab loads them (the first tab the logger recorded)"""
        self.visit(f"?st={M9}&logger={TEKBOX_M9}&from=2024-10-15&to=2024-10-17&res=full")
        self.assertEqual(self.controls(), (M9, TEKBOX_M9, "2024-10-15", "2024-10-17", "full"))
        self.assertEqual(self.props["tabs.value"], "SIS2024-03")
        req = self.tab_requests["SIS2024-03"]
        self.assertEqual((req["logger"], req["start"], req["end"], req["mode"]),
                         (TEKBOX_M9, "2024-10-15", "2024-10-17", "full"))
        self.assertEqual(self.fetches, ["SIS2024-03"])
        self.assertIsNone(self.note())

    def test_link_bad_parts(self):
        """a link with an unknown logger, a bad date or res: the page's defaults for them; an unknown station: nothing selected, nothing loaded"""
        self.visit(f"?st={M9}&logger=nope&from=2024-13-01&res=hourly")
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertEqual(self.fetches, ["SIS2024-03"])
        self.visit("?st=NOPE")
        self.assertIsNone(self.props["mast.value"])
        self.assertIsNone(self.props["loaded.data"])
        self.assertEqual(self.tab_labels(), [])
        self.assertEqual(self.fetches, ["SIS2024-03"])

    def test_back_forward(self):
        """back and forward (the query changes): the controls are set to it and the tabs load it, without a press"""
        self.visit("")
        self.set("mast.value", M9)
        a = self.press()
        self.set("logger.value", CAMPBELL_M9)
        b = self.press()
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")      # SIS2024-03 is not Campbell's
        self.visit(a)       # back
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertEqual(self.props["loaded.data"]["logger"], ALL_M9)
        self.assertEqual(self.tab_requests[self.props["tabs.value"]]["logger"], ALL_M9)
        self.visit(b)       # forward
        self.assertEqual(self.controls()[:2], (M9, CAMPBELL_M9))
        self.assertEqual(self.tab_requests["SIS2026-02"]["logger"], CAMPBELL_M9)
        self.visit("")      # back to the page as it was opened
        self.assertIsNone(self.props["loaded.data"])
        self.assertIsNone(self.props["mast.value"])
        self.assertEqual(self.tab_labels(), [])
        self.assertIsNone(self.note())

    def test_no_loop(self):
        """only the Load button writes the query; parsing it writes no query back (the address bar's form is written with replaceState, which runs no callback); one Load is one load, also when the browser reports the new query twice; the gate stops a second load of a request in flight"""
        writers = [d for d in self.deps() if "url.search" in d["output"]]
        self.assertEqual(len(writers), 1)
        self.assertEqual([(i["id"], i["property"]) for i in writers[0]["inputs"]], [("load", "n_clicks")])
        self.assertIn("history.replaceState", callbacks.REPLACE_JS)
        self.assertNotIn("pushState", callbacks.REPLACE_JS)
        self.visit("")
        self.set("mast.value", M9)
        q = self.press()
        n = len(self.server.requests)
        self.visit(q)       # dcc.Location reports its new search again
        self.assertEqual(self.server.requests[n:], [])
        self.assertEqual(self.fetches, ["SIS2024-03"])
        self.assertEqual(self.calls.count("press_load"), 1)
        # a request in flight: the gate passes it once
        req = self.tab_requests["SIS2024-03"]
        other = query.load_part(self.props["loaded.data"]) | {"res": "full"}
        self.visit(query.build(other))
        self.assertEqual(self.fetches[-1], "SIS2024-03")
        full = self.tab_requests["SIS2024-03"]
        self.assertNotEqual(full["key"], req["key"])
        again = dict(full, key=full["key"][:4] + ["daily"])     # another request, not loaded yet
        self.assertIsNotNone(self.gate(again, "SIS2024-03"))        # passes, marked pending
        self.assertIsNone(self.gate(again, "SIS2024-03"))           # the same again: stopped


# ---- without the Load button: nuki v3 -----------------------------------------------------------

class LiveTest(Page):
    LOAD_BUTTON = False

    def test_unchanged(self):
        """nuki v3 without a query: the first mast is selected and its first tab loads at once, as before; the query then follows the controls (replace: no history entry); no Load button"""
        self.visit("")
        first = self.props["mast.value"]
        self.assertEqual(first, M6)
        self.assertEqual(self.fetches, [self.props["tabs.value"]])
        loaded = self.props["loaded.data"]
        self.assertEqual(loaded["st"], M6)
        q = self.props["url-query.data"]
        self.assertTrue(q.startswith(f"?st={M6}&logger="), q)
        self.assertIn("&in=" + self.props["tabs.value"], q)
        self.assertEqual(self.props["url.search"], "")      # no history entry
        self.assertFalse([d for d in self.deps() if "url.search" in d["output"]])
        show = next(d for d in self.deps() if d["output"] == "tab-content.children")
        self.assertEqual([(i["id"], i["property"]) for i in show["inputs"]],
                         [("tabs", "value"), ("tab-stores-rev", "data"), ("logger", "value"),
                          ("period", "start_date"), ("period", "end_date"), ("resolution", "value")])

    def test_controls_load_at_once(self):
        """nuki v3: a control change loads at once (no press) and the query follows"""
        self.visit("")
        self.set("mast.value", M9)
        self.assertEqual(self.fetches[-1], "SIS2024-03")
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2024-03")
        self.set("logger.value", CAMPBELL_M9)
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")
        self.assertEqual(self.fetches[-1], "SIS2026-02")
        q = self.props["url-query.data"]
        self.assertIn("logger=serial:NUKI-SIS-M9:12215&from=2026-09-19", q)
        self.assertTrue(q.endswith("&in=SIS2026-02"))
        # the logger back to All loggers: its default period, as before T3
        self.set("logger.value", ALL_M9)
        self.assertEqual((self.props["period.start_date"], self.props["period.end_date"]), PERIOD)

    def test_st_link(self):
        """nuki v3 with ?st=: that mast is selected (not the first) and its first tab loads once; nothing of the first mast is loaded"""
        self.visit(f"?st={M9}")
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertEqual(self.fetches, ["SIS2024-03"])
        self.assertEqual({p.get("installation") for p in self.measurement_requests()}, {"SIS2024-03"})
        stations = {p.get("station") for p in self.api_requests("v2/metadata")}
        self.assertNotIn(M6, stations)
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2024-03")

    def test_full_link(self):
        """nuki v3 with a full link (logger, period, Full, in=): the controls show it and that tab loads it once"""
        self.visit(f"?st={M9}&logger={CAMPBELL_M9}&from=2026-09-20&to=2026-09-22&res=full&in={MAST_M9}")
        self.assertEqual(self.controls(), (M9, CAMPBELL_M9, "2026-09-20", "2026-09-22", "full"))
        self.assertEqual(self.props["tabs.value"], MAST_M9)
        self.assertEqual(self.fetches, [MAST_M9])
        req = self.tab_requests[MAST_M9]
        self.assertEqual((req["logger"], req["start"], req["end"], req["mode"]),
                         (CAMPBELL_M9, "2026-09-20", "2026-09-22", "full"))


if __name__ == "__main__":
    unittest.main()
