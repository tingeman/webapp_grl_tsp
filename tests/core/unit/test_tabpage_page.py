"""Unit tests of the tab page's configuration (core/tabpage/, ``PageConfig`` and ``create_app``;
PLAN_tsp-tabs T2) with a page that is not nuki's: another prefix, no banner, no badge, its own
texts and station list, nothing preselected. The app's own page is tested with its fake API
in tests/nuki/unit/test_v3_*.py; here the client is a stub object (no HTTP, no app settings),
and the page is driven over Flask's test client.

Each test's docstring is its name in the test output ("unit: tabpage_page: <docstring>")."""
import json
import re
import unittest

import support  # noqa: F401  (sets up sys.path)

from dash import _callback  # noqa: E402
from flask import Flask  # noqa: E402

import core.tabpage  # noqa: E402
from core.mdb import api_client, download  # noqa: E402
from core.mdb import texts as mdb_texts  # noqa: E402
from core.tabpage import PageConfig, callbacks, texts  # noqa: E402

PREFIX = "/app/other/tabs/"
STATIONS = [{"name": "ST-B", "station_identifiers": ["ST-B"]},
            {"name": "ST-A", "station_identifiers": ["ST-A"]}]


class StubClient:
    """Stands in for core.mdb.api_client.Client: counts the calls, no HTTP."""

    def __init__(self):
        self.calls = []

    def masts(self):
        self.calls.append("masts")
        return [dict(m) for m in STATIONS]

    def mast(self, name):
        self.calls.append(("mast", name))
        return None


def catalogue(client):
    client.calls.append("catalogue")
    return [dict(m) for m in STATIONS]


def config(**kw):
    values = dict(url_prefix=PREFIX, page_title="Other page", title="Other title",
                  subtitle="Other subtitle", footer="Other footer", catalogue=catalogue,
                  preselect_station=False, station_label="Station",
                  station_placeholder="Choose a station", tabs_empty="Choose a station first.")
    values.update(kw)
    return PageConfig(**values)


def components(node):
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
        return " ".join(text_of(n) for n in node)
    if isinstance(node, dict):
        return text_of(node.get("props", {}).get("children"))
    return ""


class PageCase(unittest.TestCase):
    def make(self, **kw):
        self.client = StubClient()
        self.dash = core.tabpage.create_app(Flask("tabpage_test"), self.client, config(**kw))
        self.http = self.dash.server.test_client()

    def layout(self):
        r = self.http.get(PREFIX + "_dash-layout")
        self.assertEqual(r.status_code, 200)
        tree = json.loads(r.get_data(as_text=True))
        return tree, {c["props"]["id"]: c for c in components(tree) if isinstance(c["props"].get("id"), str)}

    def load_stations(self):
        """POST the page-load callback (url -> masts, mast options and value, message, the
        loaded state, Daily/Full)."""
        wanted = ["masts.data", "mast.options", "mast.value", "masts-message.children", "loaded.data",
                  "resolution.value", "link-note.children"]
        key = next(k for k in self.dash.callback_map
                   if [re.sub(r"@[0-9a-f]+$", "", o) for o in k.strip(".").split("...")] == wanted)
        outs = [{"id": o.rsplit(".", 1)[0], "property": o.rsplit(".", 1)[1]} for o in key.strip(".").split("...")]
        payload = {"output": key, "outputs": outs,
                   "inputs": [{"id": "url", "property": "pathname", "value": PREFIX},
                              {"id": "url", "property": "search", "value": ""}],
                   "changedPropIds": ["url.pathname"], "state": []}
        r = self.http.post(PREFIX + "_dash-update-component", json=payload)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
        return r.get_json()["response"]


class ConfigTest(PageCase):
    def test_tsp_fields_default_to_nuki(self):
        """the PageConfig fields added for tsp (PLAN_tsp-tabs T5) default to nuki's behaviour and wording: no default period, no footer links, the mast texts, the nuki_ download"""
        cfg = config()
        self.assertIsNone(cfg.default_period)
        self.assertEqual(cfg.footer_links, ())
        self.assertEqual((cfg.stations_unavailable, cfg.no_stations, cfg.loggers_unavailable, cfg.choose_station),
                         (mdb_texts.MASTS_UNAVAILABLE, mdb_texts.NO_MASTS, mdb_texts.LOGGERS_UNAVAILABLE,
                          mdb_texts.CHOOSE_FIRST))
        self.assertEqual(cfg.download_wording, download.NUKI)
        self.assertEqual(cfg.download_wording.prefix, "nuki")

    def test_footer_links(self):
        """footer_links: links after the footer's text (ids footer-link-<n>); without them the footer is its text alone"""
        self.make(footer_links=(("Previous version", "/app/other/v1/"),))
        tree, by_id = self.layout()
        footer = next(c for c in components(tree) if c["type"] == "Footer")
        self.assertEqual(text_of(footer), "Other footer   Previous version")
        self.assertEqual(by_id["footer-link-0"]["props"]["href"], "/app/other/v1/")
        self.make()
        tree, by_id = self.layout()
        footer = next(c for c in components(tree) if c["type"] == "Footer")
        self.assertEqual(footer["props"]["children"], "Other footer")
        self.assertNotIn("footer-link-0", by_id)

    def test_default_period(self):
        """default_period: a logger gets that period (its picker range widened to include it); without it the logger's own first..last day"""
        import datetime as dt
        masts = [{"name": "ST-A", "station_identifiers": ["ST-A"],
                  "loggers": [{"value": "serial:ST-A:1", "first": "2023-09-19T00:00:00Z", "last": "2025-01-02T00:00:00Z"}]}]
        cfg = config(default_period=lambda: (dt.date(2016, 8, 1), dt.date(2026, 12, 15)))
        self.assertEqual(callbacks.period_values(cfg, masts, "serial:ST-A:1"),
                         ("2016-08-01", "2026-12-15", "2016-08-01", "2026-12-15", "2026-12-15"))
        self.assertEqual(callbacks.period_values(config(), masts, "serial:ST-A:1"),
                         ("2023-09-19", "2025-01-02", "2023-09-19", "2025-01-02", "2025-01-02"))
        self.assertEqual(callbacks.period_values(cfg, masts, None), (None,) * 5)

    def test_station_labels_and_texts(self):
        """an entry's label is the dropdown option's label (else its name); the page's texts for a station list that cannot be loaded or is empty"""
        labelled = [{"name": "ST-A", "label": "ST-A · Alpha", "station_identifiers": ["ST-A"]}]
        self.make(catalogue=lambda client: labelled)
        r = self.load_stations()
        self.assertEqual(r["mast"]["options"], [{"label": "ST-A · Alpha", "value": "ST-A"}])

        def broken(client):
            raise api_client.ApiError("Down.", "test")
        self.make(catalogue=broken, stations_unavailable="No stations: {reason}")
        self.assertIn("No stations: Down.", text_of(self.load_stations()["masts-message"]["children"]))
        self.make(catalogue=lambda client: [], no_stations="Nothing here.")
        self.assertIn("Nothing here.", text_of(self.load_stations()["masts-message"]["children"]))

    def test_no_preselection(self):
        """preselect_station=False: the station dropdown has no value, in the layout and after the page-load callback (its options are the config's station list)"""
        self.make()
        _tree, by_id = self.layout()
        self.assertIsNone(by_id["mast"]["props"].get("value"))
        out = self.load_stations()
        self.assertIsNone(out["mast"]["value"])
        self.assertEqual([o["value"] for o in out["mast"]["options"]], ["ST-B", "ST-A"])
        self.assertEqual([m["name"] for m in out["masts"]["data"]], ["ST-B", "ST-A"])
        self.assertEqual(self.client.calls, ["catalogue"])      # the config's list, not Client.masts

    def test_preselection(self):
        """preselect_station=True: the page-load callback selects the first station of the list"""
        self.make(preselect_station=True)
        self.assertEqual(self.load_stations()["mast"]["value"], "ST-B")

    def test_texts_and_header(self):
        """the page's texts come from the config: title, subtitle, footer, station label and placeholder, tab text; no badge, no banner, no robots tag without them"""
        self.make()
        r = self.http.get(PREFIX)
        self.assertEqual(r.status_code, 200)
        body = r.get_data(as_text=True)
        self.assertIn("<title>Other page</title>", body)
        self.assertNotIn('name="robots"', body)
        tree, by_id = self.layout()
        types = [c.get("type") for c in components(tree)]
        self.assertNotIn("Badge", types)
        self.assertNotIn("banner", by_id)
        page = text_of(tree)
        for text in ("Other title", "Other subtitle", "Other footer", "Station"):
            self.assertIn(text, page)
        self.assertEqual(by_id["mast"]["props"]["placeholder"], "Choose a station")
        self.assertEqual(text_of(by_id["tab-content"]), "Choose a station first.")
        for cid in ("url", "masts", "model", "tab-stores", "masts-message", "mast", "logger",
                    "period", "resolution", "tabs", "tabs-note", "tab-content", "station-cards"):
            self.assertIn(cid, by_id)

    def test_badge_banner_noindex(self):
        """badge, banner (link text, url) and noindex are shown when the config sets them"""
        self.make(badge="Beta", banner=("Old page", "/app/other/"), noindex=True)
        body = self.http.get(PREFIX).get_data(as_text=True)
        self.assertIn('<meta name="robots" content="noindex, nofollow">', body)
        tree, by_id = self.layout()
        self.assertIn("Beta", text_of([c for c in components(tree) if c.get("type") == "Badge"]))
        self.assertIn(texts.BANNER, text_of(by_id["banner"]))
        self.assertEqual(by_id["banner-link"]["props"]["href"], "/app/other/")

    def test_prefix_routes_and_assets(self):
        """the page is served under its prefix: the slash redirect, its v3.css, and the base files (Bootstrap, style.css, profile.js) under <prefix>base/ with a ?m= cache buster; other names 404; nothing from a CDN"""
        self.make()
        r = self.http.get(PREFIX.rstrip("/"))
        self.assertEqual((r.status_code, r.headers.get("Location")), (301, PREFIX))
        body = self.http.get(PREFIX).get_data(as_text=True)
        links = re.findall(r'(?:href|src)="(/[^"]+)"', body)
        for name in ("base/bootstrap.min.css", "base/style.css", "base/profile.js", "assets/v3.css"):
            url = next((u for u in links if u.startswith(PREFIX + name)), None)
            self.assertIsNotNone(url, name)
            self.assertEqual(self.http.get(url).status_code, 200, url)
            if name.startswith("base/"):
                self.assertRegex(url, r"\?m=\d+$")
        self.assertLess(body.index(PREFIX + "base/bootstrap.min.css"), body.index(PREFIX + "assets/v3.css"))
        for name in ("nope.css", "v3.css", "../__init__.py"):
            self.assertEqual(self.http.get(PREFIX + "base/" + name).status_code, 404, name)
        self.assertEqual(re.findall(r'(?:src|href)\s*=\s*"((?:https?:)?//[^"]*)"', body, re.I), [])

    def test_two_pages_one_server(self):
        """two tab pages with different prefixes on one Flask server: each has its own routes, nothing global"""
        server = Flask("two_pages")
        a = core.tabpage.create_app(server, StubClient(), config())
        b = core.tabpage.create_app(server, StubClient(), config(url_prefix="/app/second/"))
        http = server.test_client()
        for prefix, dash_app in ((PREFIX, a), ("/app/second/", b)):
            body = http.get(prefix).get_data(as_text=True)
            m = re.search(r'<script id="_dash-config" type="application/json">(.*?)</script>', body, re.S)
            self.assertEqual(json.loads(m.group(1))["requests_pathname_prefix"], prefix)
            self.assertEqual(http.get(prefix + "base/style.css").status_code, 200)
            self.assertTrue(dash_app.callback_map)
        self.assertEqual(_callback.GLOBAL_CALLBACK_MAP, {})
        self.assertEqual(_callback.GLOBAL_CALLBACK_LIST, [])

    def test_prefix_checked(self):
        """a prefix without both slashes is refused; load_button defaults to False"""
        with self.assertRaises(ValueError):
            config(url_prefix="/app/other")
        self.assertFalse(config().load_button)

    def test_no_global_callback_decorator(self):
        """core/tabpage/ registers callbacks with app.callback, never the global dash.callback"""
        tabpage = support.CORE_PARENT_DIR / "core" / "tabpage"
        paths = sorted(tabpage.rglob("*.py"))
        self.assertIn(tabpage / "cards" / "data.py", paths)
        pattern = re.compile(r"^\s*@(dash\.)?callback\b|^\s*from dash import .*\bcallback\b", re.M)
        for path in paths:
            self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), path)


if __name__ == "__main__":
    unittest.main()
