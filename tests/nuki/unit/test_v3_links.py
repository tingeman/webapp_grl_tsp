"""Unit tests of links into the tab page (``?st=``, ``?in=``, ``?n=``; core/tabpage/links.py,
PLAN_tsp-tabs T4) on the stub monitoring_db API (tests/nuki/fake_api.py), counting its
requests, with the browser emulation of test_v3_load.py (``Page.settle``): with the Load
button (the tsp page's behaviour, here nuki's v3 config with load_button=True) and without
(nuki v3 as it is).

The fixture's v1 metadata (tests/nuki/fixtures/metadata.json) gives the cases: NUKI-SIS-M9
has the old identifiers SIS2024-03 (also its first borehole) and NUKI2026-M9 (also an old
identifier of its borehole SIS2026-02); GIOS-SIS and QAA2017-01 are in the metadata but not
on nuki's page (not NUKI-SIS masts). The resolution rules themselves are tested in
tests/core/unit/test_links.py.

Each test's docstring is its name in the test output ("unit: v3_links: <docstring>")."""
import unittest

from test_v3_load import LOAD_M9, M6, PERIOD, Page
from test_v3_page import ALL_M9, M9, text_of

from core.tabpage import texts  # noqa: E402
from core.tabpage.cards import card_id  # noqa: E402

DL = "_station"         # tabs.STATION: the download card's scope


def dl(part):
    return card_id("download", DL, part)


class LinkCases:
    """The cases of both modes (``self.LOAD_BUTTON``)."""

    def link_note(self):
        return text_of(self.props.get("link-note.children")) or None

    def assert_nothing_selected(self, note):
        self.assertIsNone(self.props["mast.value"])
        self.assertIsNone(self.props["loaded.data"])
        self.assertEqual(self.tab_labels(), [])
        self.assertEqual(self.measurement_requests(), [])
        self.assertEqual(self.fetches, [])
        self.assertEqual(self.link_note(), note)
        self.assertIsNone(self.props.get("url-query.data"))     # the address bar keeps the link

    def check_n_link(self):
        """?n= (lower case, old identifiers): M9 with the tab of SIS2026-02, loaded once without a press, the clean form written, no note, the v1 metadata fetched once (no request of its own)"""
        self.visit("?n=nuki2026-m9")
        self.assertEqual(self.controls(), (M9, ALL_M9, PERIOD[0], PERIOD[1], "daily"))
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")
        self.assertEqual(self.fetches, ["SIS2026-02"])
        self.assertEqual({p.get("installation") for p in self.measurement_requests()}, {"SIS2026-02"})
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2026-02")
        self.assertNotIn("press_load", self.calls)
        self.assertIsNone(self.link_note())
        self.assertEqual(len(self.api_requests("v1/metadata")), 1)
        self.assertNotIn(M6, {p.get("station") for p in self.api_requests("v2/metadata")})

    def check_not_found(self):
        """a link to nothing in monitoring_db: the not-found note, nothing selected (not even the first mast), no measurement request"""
        self.visit("?n=sis2019-02")
        self.assert_nothing_selected(texts.LINK_NOT_FOUND.format(name="sis2019-02"))
        # the user picks a mast: the note goes
        self.set("mast.value", M9)
        self.assertIsNone(self.link_note())

    def check_not_on_page(self):
        """a link to a station or installation of monitoring_db that is not on this page: the not-on-page note, nothing selected, no measurement request"""
        self.visit("?n=qaa2017-01")
        self.assert_nothing_selected(texts.LINK_NOT_ON_PAGE.format(name="qaa2017-01"))
        self.visit("?in=GIOS-SIS")
        self.assert_nothing_selected(texts.LINK_NOT_ON_PAGE.format(name="GIOS-SIS"))

    def check_mismatch(self):
        """st and in disagree: in wins (M9, tab SIS2026-02) with a note, loaded once; the note goes when another mast is picked"""
        self.visit(f"?st={M6}&in=sis2026-02")
        self.assertEqual(self.props["mast.value"], M9)
        self.assertEqual(self.props["tabs.value"], "SIS2026-02")
        self.assertEqual(self.fetches, ["SIS2026-02"])
        self.assertEqual(self.link_note(), texts.LINK_MISMATCH.format(installation="SIS2026-02", station=M9,
                                                                      asked=M6))
        self.assertEqual(self.props["url-query.data"], LOAD_M9 + "&in=SIS2026-02")
        self.set("mast.value", M6)
        self.assertIsNone(self.link_note())


class LoadLinkTest(LinkCases, Page):
    LOAD_BUTTON = True

    def test_n_link(self):
        """with load_button: ?n= (lower case, old identifiers): M9 with the tab of SIS2026-02, loaded once without a press, the clean form written, no note, the v1 metadata fetched once (no request of its own)"""
        self.check_n_link()

    def test_not_found(self):
        """with load_button: a link to nothing in monitoring_db: the not-found note, nothing selected, no measurement request; picking a mast removes the note"""
        self.check_not_found()

    def test_not_on_page(self):
        """with load_button: a link to a station or installation not on this page: the not-on-page note, nothing selected, no measurement request"""
        self.check_not_on_page()

    def test_mismatch(self):
        """with load_button: st and in disagree: in wins with a note, loaded once; the note goes when another mast is picked"""
        self.check_mismatch()

    def test_download_follows_loaded(self):
        """with load_button: the download card follows the loaded station, not the dropdown's draft: its loggers, years and file are M9's after M6 is picked without Load"""
        self.visit("?st=" + M9)
        m9_loggers = [o["value"] for o in self.props["logger.options"] if not o["value"].startswith("all:")]
        self.set("mast.value", M6)      # a draft: not loaded
        self.assertEqual(self.props["loaded.data"]["mast"], M9)
        loaded, masts = self.props["loaded.data"], self.props["masts.data"]
        r = self.post("tick_download_loggers",
                      [(dl("loggers"), "options"), (dl("loggers"), "value"), (dl("all"), "value")],
                      [("loaded", "data", loaded), (dl("all"), "value", ["all"]), (dl("loggers"), "value", [])],
                      state=[("masts", "data", masts)])
        ticks = next(v for k, v in r.items() if '"part":"loggers"' in k)
        self.assertEqual([o["value"] for o in ticks["options"]], m9_loggers)
        self.assertEqual(ticks["value"], m9_loggers)
        r = self.post("set_download_years",
                      [(dl("from"), "options"), (dl("from"), "value"), (dl("to"), "options"), (dl("to"), "value")],
                      [(dl("loggers"), "value", m9_loggers)],
                      state=[("loaded", "data", loaded), ("masts", "data", masts)])
        first = next(v for k, v in r.items() if '"part":"from"' in k)["value"]
        last = next(v for k, v in r.items() if '"part":"to"' in k)["value"]
        self.assertEqual((first, last), (2024, 2026))
        r = self.post("make_download", [(dl("file"), "data"), (dl("message"), "children")],
                      [(dl("button"), "n_clicks", 1)],
                      state=[("loaded", "data", loaded), (dl("loggers"), "value", m9_loggers),
                             (dl("from"), "value", first), (dl("to"), "value", last), ("masts", "data", masts)])
        message = next(v for k, v in r.items() if '"part":"message"' in k)["children"]
        self.assertIn(f"nuki_{M9}_2024-2026.xlsx", text_of(message))
        # the card's wiring: the loaded state, never the dropdown
        for d in self.deps():
            if "download" in d["output"]:
                ids = [(i["id"], i["property"]) for i in d["inputs"] + d["state"]]
                self.assertNotIn(("mast", "value"), ids, d["output"])


class LiveLinkTest(LinkCases, Page):
    LOAD_BUTTON = False

    def test_n_link(self):
        """nuki v3: ?n= (lower case, old identifiers): M9 with the tab of SIS2026-02 (not the first mast), loaded once, the clean form written, no note, the v1 metadata fetched once (no request of its own)"""
        self.check_n_link()

    def test_not_found(self):
        """nuki v3: a link to nothing in monitoring_db: the not-found note and nothing selected (not the first mast), no measurement request; picking a mast loads it and removes the note"""
        self.check_not_found()
        self.assertEqual(self.fetches, ["SIS2024-03"])

    def test_not_on_page(self):
        """nuki v3: a link to a station or installation not on this page (a TSP borehole): the not-on-page note, nothing selected, no measurement request"""
        self.check_not_on_page()

    def test_mismatch(self):
        """nuki v3: st and in disagree: in wins with a note, loaded once; the note goes when another mast is picked"""
        self.check_mismatch()

    def test_download_follows_dropdown(self):
        """nuki v3: the download card still follows the station dropdown"""
        ids = set()
        for d in self.deps():
            if "download" in d["output"]:
                ids |= {(i["id"], i["property"]) for i in d["inputs"] + d["state"]}
        self.assertIn(("mast", "value"), ids)
        self.assertNotIn(("loaded", "data"), ids)


if __name__ == "__main__":
    unittest.main()
