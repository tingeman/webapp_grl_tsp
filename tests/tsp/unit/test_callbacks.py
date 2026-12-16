"""The page through its callbacks (POST /app/tsp/v1/_dash-update-component, as the browser does,
via tests/tsp/dash_page.py and the Flask test client), against the fake API: what a user sees
after choosing, loading and sliding, and which API requests that takes."""
import dataclasses
import datetime as dt
import unittest
from unittest import mock

import support

from v1 import callbacks
import dash_page
from v1 import texts

EARLIEST = "1960-08-01"


def today():
    return dt.datetime.now(dt.timezone.utc).date()


def loaded(station="QAA2017-03", device=None, full=False, **env):
    """A page with ``station`` chosen (and ``device``, if the station has several) and loaded."""
    server = support.api()
    page = support.open_page(support.api_url(server), **env)
    page.set("station.value", station)
    if device:
        page.set("device.value", device)
    page.click("full" if full else "load")
    return server, page


def trumpet_title(page):
    return dash_page.legend_title(page.value("trumpet-graph.figure"))


def table_rows(page):
    """The rows (lists of cell texts) of the year's table."""
    def rows(node):
        if isinstance(node, list):
            return [r for n in node for r in rows(n)]
        if isinstance(node, dict) and "props" in node:
            if node.get("type") == "Tr":
                return [dash_page.texts_of(node["props"].get("children"))]
            return rows(node["props"].get("children"))
        return []
    return rows(page.value("trumpet-table.children"))


class PageTest(unittest.TestCase):

    def test_page_open(self):
        """the page lists the boreholes with ground temperatures below the surface and the last 10 years as period"""
        server = support.api()
        page = support.open_page(support.api_url(server))
        options = [o["value"] for o in page.value("station.options")]
        self.assertEqual(options, ["GIOS-ITI", "GIOS-SIS", "ILU16013T", "KAN-OBO-B", "KAN2005-01", "NUKI-SIS-M9",
                                   "QAA2017-03"])
        day = today()
        first_year = (day.year if day.month >= 8 else day.year - 1) - 9
        self.assertEqual(page.value("period.start_date"), f"{first_year}-08-01")
        self.assertEqual(page.value("period.end_date"), day.isoformat())
        self.assertEqual(page.value("period.min_date_allowed"), EARLIEST)
        self.assertEqual(support.requests_to(server, "daily"), [])
        self.assertEqual(page.text("stations-message.children"), "")

    def test_logger_selection(self):
        """a borehole with one logger preselects it; with two the user chooses"""
        server = support.api()
        page = support.open_page(support.api_url(server))
        page.set("station.value", "QAA2017-03")
        self.assertEqual(page.value("device.value"), "serial:A522C4")
        page.set("station.value", "ILU16013T")
        self.assertIsNone(page.value("device.value"))
        self.assertEqual(sorted(o["label"] for o in page.value("device.options")),
                         ["A521E2 — Geoprecision", "A521E3 — Geoprecision"])
        page.click("load")
        self.assertIn(texts.CHOOSE_FIRST, page.text("message.children"))
        self.assertEqual(support.requests_to(server, "daily"), [])

    def test_load(self):
        """Load shows the time series and the trumpet of the default year with the golden ALT 1.97 m"""
        server, page = loaded()
        self.assertIn("Loaded QAA2017-03 (A522C4)", page.text("message.children"))
        data = page.value("data.data")
        self.assertEqual(data["trumpets"]["years"], [2021, 2022])
        self.assertEqual(page.value("year.value"), 2021)
        self.assertEqual(sorted(page.value("year.marks")), ["2021", "2022"])
        self.assertFalse(page.value("year.disabled"))
        title = trumpet_title(page)
        for line in ("Hole: QAA2017-03", "Period: 2021-2022", "ALT: 1.97 m", "T: -8.3 °C @ 20.0 m"):
            self.assertIn(line, title)
        self.assertNotIn("Coverage", title)
        traces = dash_page.traces(page.value("trumpet-graph.figure"))
        self.assertEqual(sorted(traces), ["Average", "Maximum", "Minimum"])
        self.assertAlmostEqual(dash_page.array(traces["Maximum"]["x"])[0], 15.7, delta=0.1)
        rows = table_rows(page)
        self.assertEqual(len(rows), 21)                 # header + 20 depths
        self.assertEqual(rows[1][0], "0.1")
        self.assertEqual(rows[-1][0], "20")
        self.assertEqual(rows[-1][-1], "365")
        ts = page.value("ts-graph.figure")
        self.assertEqual(len(ts["data"]), 20)
        self.assertEqual(ts["data"][0]["name"], "0.1 m")
        self.assertEqual(ts["layout"]["shapes"][0]["x0"], "2021-08-01")
        timing = page.text("timing-server.children")
        self.assertIn(texts.TIMING_REQUESTS, timing)
        self.assertEqual(len(support.requests_to(server, "daily")), 4)    # 10 years in 3-year chunks

    def test_slider_and_mode_without_requests(self):
        """the year slider and the mode toggle redraw the trumpet and table without an API request"""
        server, page = loaded()
        n_requests = len(server.requests)
        x_means = page.value("trumpet-graph.figure")["layout"]["xaxis"]["range"]
        page.set("year.value", 2022)
        title = trumpet_title(page)
        self.assertIn("Period: 2022-2023", title)
        self.assertIn("Coverage: 0 %", title)          # one (partial) day of 365
        self.assertIn("incomplete", page.text("year-label.children"))
        self.assertEqual(page.value("trumpet-graph.figure")["layout"]["xaxis"]["range"], x_means)
        self.assertEqual(page.value("ts-graph.figure")["layout"]["shapes"][0]["x0"], "2022-08-01")
        self.assertEqual(table_rows(page)[1][-1], "1")
        page.set("year.value", 2021)
        page.set("mode.value", "extremes")
        title = trumpet_title(page)
        self.assertIn(texts.TR_MODE_EXTREMES, title)
        self.assertIn("Period: 2021-2022", title)
        self.assertEqual(page.value("trumpet-graph.figure")["layout"]["xaxis"]["range"], [-35, 25])
        self.assertEqual(x_means, [-30, 20])
        surface_max = dash_page.array(dash_page.traces(page.value("trumpet-graph.figure"))["Maximum"]["x"])[0]
        self.assertGreater(surface_max, 16.7)          # the daily maxima are higher than the means
        self.assertEqual(len(server.requests), n_requests)

    def test_no_data_hint_and_full_record(self):
        """a period without data points to Full record, which loads the old record from TSP_EARLIEST"""
        server, page = loaded("KAN-OBO-B")
        message = page.text("message.children")
        self.assertIn("No ground temperature data for KAN-OBO-B", message)
        self.assertIn("Full record", message)
        self.assertIsNone(page.value("data.data"))
        self.assertTrue(page.value("year.disabled"))
        server.reset()
        page.click("full")
        self.assertEqual(page.value("period.start_date"), EARLIEST)
        self.assertEqual(page.value("period.end_date"), today().isoformat())
        self.assertEqual(page.value("data.data")["trumpets"]["years"], [1968])
        self.assertIn("Period: 1968-1969", trumpet_title(page))
        params = support.requests_to(server, "daily")
        self.assertEqual(min(p["start"] for p in params), "1960-08-01T00:00:00Z")
        self.assertEqual(max(p["end"] for p in params)[:10], today().isoformat())

    def test_incomplete_year(self):
        """an incomplete year is marked on the slider and in the legend with its coverage"""
        server, page = loaded("GIOS-ITI", full=True)
        self.assertEqual(page.value("year.value"), 2023)
        self.assertTrue(page.value("year.marks")["2023"]["style"])     # marked
        title = trumpet_title(page)
        self.assertIn("Coverage: 5–37 %", title)      # 20 and 135 of 366 days
        self.assertIn("ALT: n/a", title)

    def test_api_down(self):
        """an unreachable API gives a message on the page instead of the borehole list, and Load says so too"""
        page = support.open_page(f"http://127.0.0.1:{support.closed_port()}/mdb")
        self.assertIn("could not be loaded", page.text("stations-message.children"))
        self.assertIn(texts.API_UNREACHABLE, page.text("stations-message.children"))
        self.assertEqual(page.value("station.options"), [])
        page.set("station.value", "QAA2017-03")
        page.set("device.value", "serial:A522C4")
        page.click("load")
        self.assertIn(texts.API_UNREACHABLE, page.text("message.children"))
        self.assertIsNone(page.value("data.data"))

    def test_api_error_during_load(self):
        """an API error during a load is shown, and the next load works again"""
        server = support.api()
        page = support.open_page(support.api_url(server))
        page.set("station.value", "QAA2017-03")
        server.force = (500, {"error": {"code": "INTERNAL_ERROR", "message": "Database unavailable.",
                                        "details": {}}})
        server.force_only = "daily"
        page.click("load")
        message = page.text("message.children")
        self.assertIn("Database unavailable.", message)
        self.assertNotIn("Traceback", message)
        self.assertIn(texts.TR_EMPTY, dash_page.dumps(page.value("trumpet-graph.figure")))
        server.force = None
        page.click("load")
        self.assertIn("ALT: 1.97 m", trumpet_title(page))

    def test_timeout_during_load(self):
        """a load that exceeds MDB_API_TIMEOUT_S ends with the timeout message"""
        server = support.api()
        page = support.open_page(support.api_url(server), MDB_API_TIMEOUT_S=0.2)
        page.set("station.value", "QAA2017-03")
        server.delay = 1.0
        page.click("load")
        self.assertIn("did not answer within 0.2 s", page.text("message.children"))


# ---- the time series in full resolution (switch "Daily", zoom) ---------------------------

MONTH = ("2021-08-01", "2021-08-31")        # the raw fixture's month (one hourly record)
YEAR = ("2021-08-01", "2022-08-01")         # the golden year (years 2021 and 2022)
ERROR_500 = (500, {"error": {"code": "INTERNAL_ERROR", "message": "Database unavailable.",
                             "details": {}}})


def loaded_ts(daily=True, period=MONTH, **env):
    """QAA2017-03 loaded for ``period`` with the Daily switch on or off."""
    server = support.api()
    page = support.open_page(support.api_url(server), **env)
    page.set("station.value", "QAA2017-03")
    page.set("period.start_date", period[0])
    page.set("period.end_date", period[1])
    if not daily:
        page.set("ts-daily.value", False)
    page.click("load")
    return server, page


def ts_traces(page):
    return page.value("ts-graph.figure")["data"]


def xs(trace):
    return dash_page.array(trace["x"])


def window_request(server):
    """(start, end) of the only raw request."""
    (params,) = support.requests_to(server, "raw")
    return params["start"], params["end"]


def revision(page):
    return page.value("ts-graph.figure")["layout"]["uirevision"]


def zoom_to(page, lo, hi):
    page.set("ts-graph.relayoutData", {"xaxis.range[0]": lo, "xaxis.range[1]": hi})


class FullResolutionTest(unittest.TestCase):

    def test_switch_on_load_is_daily_only(self):
        """switch on (default) + Load requests only daily and draws the daily means as before"""
        server, page = loaded_ts()
        self.assertTrue(page.value("ts-daily.value"))
        self.assertEqual(support.requests_to(server, "raw"), [])
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_DAILY)
        traces = ts_traces(page)
        self.assertEqual(len(traces), 20)
        self.assertNotIn("meta", traces[0])
        self.assertIn("min", traces[0]["hovertemplate"])
        self.assertEqual(page.value("ts-graph.figure")["layout"]["shapes"][0]["x0"], "2021-08-01")

    def test_switch_off_load_draws_raw(self):
        """switch off + Load requests daily and raw and draws raw traces in the daily order, labelled all measurements"""
        _, page_d = loaded_ts()
        server, page = loaded_ts(daily=False)
        self.assertGreaterEqual(len(support.requests_to(server, "daily")), 1)
        self.assertEqual(window_request(server), ("2021-08-01T00:00:00Z", "2021-08-31T23:59:59Z"))
        daily, raw = ts_traces(page_d), ts_traces(page)
        self.assertEqual([t["name"] for t in raw], [t["name"] for t in daily])
        self.assertEqual([t["line"]["color"] for t in raw], [t["line"]["color"] for t in daily])
        self.assertEqual(len({t["meta"] for t in raw}), 20)
        self.assertEqual(len(xs(raw[0])), 744)
        self.assertNotIn("min", raw[0]["hovertemplate"])
        self.assertIn("0.1 m", raw[0]["hovertemplate"])
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_ALL)
        self.assertEqual(page.value("ts-graph.figure")["layout"]["shapes"][0]["x0"], "2021-08-01")
        self.assertIn("Loaded QAA2017-03", page.text("message.children"))
        self.assertIn(texts.TIMING_REQUESTS, page.text("timing-server.children"))

    def test_switch_off_load_thinned_label(self):
        """a dense window is thinned and the label says so with the bin width"""
        with mock.patch.object(callbacks, "RAW_MAX_POINTS", 100):
            _, page = loaded_ts(daily=False)
        label = page.text("ts-resolution.children")
        self.assertEqual(label, "Thinned: min/max per ~15 h (zoom in for all measurements)")
        self.assertLessEqual(len(xs(ts_traces(page)[0])), 101)

    def test_toggle_refetches_stored_period_and_keeps_year_band(self):
        """toggling with data re-fetches the stored period in the other resolution and keeps the year band"""
        server, page = loaded_ts(period=YEAR)
        page.set("year.value", 2022)
        server.reset()
        page.set("ts-daily.value", False)
        self.assertEqual(support.requests_to(server, "daily"), [])
        raw = sorted(support.requests_to(server, "raw"), key=lambda r: r["start"])   # one hydrological year per request, arrival order varies
        self.assertEqual((raw[0]["start"], raw[-1]["end"]),
                         ("2021-08-01T00:00:00Z", "2022-08-01T23:59:59Z"))
        self.assertIn("meta", ts_traces(page)[0])
        self.assertEqual(page.value("ts-graph.figure")["layout"]["shapes"][0]["x0"], "2022-08-01")
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_ALL)
        server.reset()
        page.set("ts-daily.value", True)
        self.assertEqual(support.requests_to(server, "raw"), [])
        self.assertEqual(len(support.requests_to(server, "daily")), 1)
        self.assertNotIn("meta", ts_traces(page)[0])
        self.assertEqual(page.value("ts-graph.figure")["layout"]["shapes"][0]["x0"], "2022-08-01")
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_DAILY)

    def test_toggle_while_zoomed_fetches_visible_window(self):
        """a zoom in daily mode makes no request; toggling to raw afterwards fetches only the zoomed window"""
        server, page = loaded_ts()
        server.reset()
        zoom_to(page, "2021-08-10 00:00:00", "2021-08-12 06:00:00")      # daily: no request
        self.assertEqual(server.requests, [])
        page.set("ts-daily.value", False)
        self.assertEqual(support.requests_to(server, "daily"), [])
        self.assertEqual(window_request(server), ("2021-08-10T00:00:00Z", "2021-08-12T06:00:00Z"))
        x = xs(ts_traces(page)[0])
        self.assertEqual((x[0], x[-1]), ("2021-08-10T00:00:00", "2021-08-12T06:00:00"))

    def test_toggle_zoomed_sets_explicit_x_range_both_ways(self):
        """zoom then toggle to daily: xaxis.range equals the window, no autorange; back to raw: that window is requested and shown"""
        server, page = loaded_ts()
        zoom_to(page, "2021-08-10 00:00:00", "2021-08-12 06:00:00")
        page.set("ts-daily.value", False)
        server.reset()
        page.set("ts-daily.value", True)
        axis = page.value("ts-graph.figure")["layout"]["xaxis"]
        self.assertEqual(list(axis["range"]), ["2021-08-10 00:00:00", "2021-08-12 06:00:00"])
        self.assertFalse(axis.get("autorange"))
        server.reset()
        page.set("ts-daily.value", False)
        self.assertEqual(window_request(server), ("2021-08-10T00:00:00Z", "2021-08-12T06:00:00Z"))
        axis = page.value("ts-graph.figure")["layout"]["xaxis"]
        self.assertEqual(list(axis["range"]), ["2021-08-10 00:00:00", "2021-08-12 06:00:00"])
        self.assertFalse(axis.get("autorange"))

    def test_toggle_without_window_has_no_explicit_range(self):
        """toggling with no zoom, or after an autorange relayout, leaves the x range to autorange"""
        server, page = loaded_ts()
        page.set("ts-daily.value", False)
        self.assertIsNone(page.value("ts-graph.figure")["layout"]["xaxis"].get("range"))
        zoom_to(page, "2021-08-03 00:00:00", "2021-08-04 00:00:00")
        page.set("ts-graph.relayoutData", {"xaxis.autorange": True})
        page.set("ts-daily.value", True)
        self.assertIsNone(page.value("ts-graph.figure")["layout"]["xaxis"].get("range"))

    def test_toggle_without_data_makes_no_request(self):
        """toggling the switch before anything is loaded does nothing and requests nothing"""
        server = support.api()
        page = support.open_page(support.api_url(server))
        before = page.value("ts-graph.figure")
        server.reset()
        page.set("ts-daily.value", False)
        page.set("ts-daily.value", True)
        self.assertEqual(server.requests, [])
        self.assertEqual(page.value("ts-graph.figure"), before)

    def test_zoom_requests_window_and_patches_by_key(self):
        """a zoom in raw mode requests raw for the window only (clipped to the period) and patches traces by key"""
        server, page = loaded_ts(daily=False)
        keys = [t["meta"] for t in ts_traces(page)]
        self.assertEqual(page.value("ts-view.data")["keys"], keys)
        page.value("ts-view.data")["keys"][0] = "no-such-sensor"     # no data for it in the answer
        server.reset()
        page.set("ts-graph.relayoutData", {"xaxis.range[0]": "2021-08-03 12:34:56.789",
                                           "xaxis.range[1]": "2021-08-04 12:00:00.000",
                                           "yaxis.range[0]": -5, "yaxis.range[1]": 5})
        self.assertEqual(support.requests_to(server, "daily"), [])
        self.assertEqual(window_request(server), ("2021-08-03T12:34:56Z", "2021-08-04T12:00:00Z"))
        traces = ts_traces(page)
        self.assertEqual(xs(traces[0]), [])
        x = xs(traces[1])
        self.assertEqual((x[0], x[-1]), ("2021-08-03T13:00:00", "2021-08-04T12:00:00"))
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_ALL)
        server.reset()
        page.set("ts-graph.relayoutData", {"xaxis.range": ["2021-07-20 00:00:00", "2021-08-02 00:00:00"]})
        self.assertEqual(window_request(server), ("2021-08-01T00:00:00Z", "2021-08-02T00:00:00Z"))

    def test_zoom_thinned_view_label(self):
        """zooming in to a window with few points changes the label from thinned to all measurements"""
        with mock.patch.object(callbacks, "RAW_MAX_POINTS", 100):
            _, page = loaded_ts(daily=False)
            self.assertIn("Thinned", page.text("ts-resolution.children"))
            zoom_to(page, "2021-08-03 00:00:00", "2021-08-04 00:00:00")
            self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_ALL)
            page.set("ts-graph.relayoutData", {"xaxis.autorange": True, "yaxis.autorange": True})
            self.assertIn("Thinned", page.text("ts-resolution.children"))

    def test_autorange_returns_to_overview(self):
        """an x autorange (reset axes) fetches the whole period again"""
        server, page = loaded_ts(daily=False)
        zoom_to(page, "2021-08-03 00:00:00", "2021-08-04 00:00:00")
        self.assertEqual(len(xs(ts_traces(page)[1])), 25)
        server.reset()
        page.set("ts-graph.relayoutData", {"xaxis.autorange": True})
        self.assertEqual(window_request(server), ("2021-08-01T00:00:00Z", "2021-08-31T23:59:59Z"))
        self.assertEqual(len(xs(ts_traces(page)[1])), 744)

    def test_other_relayouts_make_no_request(self):
        """zoom in daily mode, autosize and y-only relayouts make no request and change nothing"""
        server, page = loaded_ts()
        server.reset()
        zoom_to(page, "2021-08-03", "2021-08-04")
        self.assertEqual(server.requests, [])
        server, page = loaded_ts(daily=False)
        before = page.value("ts-graph.figure")
        server.reset()
        for relayout in ({"autosize": True}, {"yaxis.range[0]": -3, "yaxis.range[1]": 2},
                         {"yaxis.autorange": True}, {"xaxis.range[0]": "nonsense", "xaxis.range[1]": "x"},
                         {"xaxis.range[0]": "2030-01-01", "xaxis.range[1]": "2030-01-02"}, None):
            page.set("ts-graph.relayoutData", relayout)
        self.assertEqual(server.requests, [])
        self.assertEqual(page.value("ts-graph.figure"), before)

    def test_year_slider_moves_band_in_raw_mode(self):
        """the year slider's Patch still moves the year band when the time series is raw"""
        server, page = loaded_ts(daily=False, period=YEAR)
        server.reset()
        page.set("year.value", 2022)
        self.assertEqual(server.requests, [])
        fig = page.value("ts-graph.figure")
        self.assertEqual(fig["layout"]["shapes"][0]["x0"], "2022-08-01")
        self.assertEqual(fig["layout"]["annotations"][0]["text"], "2022–2023")
        self.assertIn("meta", fig["data"][0])

    def test_api_error_on_zoom_shows_alert_and_keeps_figure(self):
        """an API error on a zoom or a toggle shows the alert and leaves the figure as it is"""
        server, page = loaded_ts(daily=False)
        before = page.value("ts-graph.figure")
        server.force, server.force_only = ERROR_500, "raw"
        zoom_to(page, "2021-08-03 00:00:00", "2021-08-04 00:00:00")
        self.assertIn("Database unavailable.", page.text("message.children"))
        self.assertEqual(page.value("ts-graph.figure"), before)
        server.force = None
        page.set("ts-daily.value", True)
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_DAILY)
        daily_fig = page.value("ts-graph.figure")
        server.force, server.force_only = ERROR_500, "raw"
        page.set("ts-daily.value", False)       # toggle to raw fails
        self.assertIn("Database unavailable.", page.text("message.children"))
        self.assertEqual(page.text("ts-resolution.children"), texts.TS_RES_DAILY)
        self.assertEqual(page.value("ts-graph.figure"), daily_fig)

    def test_failed_toggle_then_zoom_keeps_daily_figure(self):
        """a failed toggle to raw resets the switch to daily and the next zoom makes no raw request and leaves the daily figure intact"""
        server, page = loaded_ts()
        before = page.value("ts-graph.figure")
        server.force, server.force_only = ERROR_500, "raw"
        page.set("ts-daily.value", False)
        self.assertIn("Database unavailable.", page.text("message.children"))
        self.assertIs(page.value("ts-daily.value"), True)
        self.assertEqual(page.value("ts-view.data")["resolution"], "daily")
        server.force = None
        server.reset()
        zoom_to(page, "2021-08-10 00:00:00", "2021-08-12 06:00:00")
        self.assertEqual(server.requests, [])
        self.assertEqual(page.value("ts-graph.figure"), before)

    def test_toggle_to_drawn_resolution_makes_no_request(self):
        """setting the switch to the resolution already drawn requests nothing and changes nothing"""
        server, page = loaded_ts()
        before = page.value("ts-graph.figure")
        server.reset()
        page.set("ts-daily.value", True)
        self.assertEqual(server.requests, [])
        self.assertEqual(page.value("ts-graph.figure"), before)
        server, page = loaded_ts(daily=False)
        before = page.value("ts-graph.figure")
        server.reset()
        page.set("ts-daily.value", False)
        self.assertEqual(server.requests, [])
        self.assertEqual(page.value("ts-graph.figure"), before)

    def test_view_store_resolution(self):
        """ts-view.resolution is the resolution drawn: after a load in both modes, a toggle, a raw zoom and a failed toggle"""
        _, page = loaded_ts()
        self.assertEqual(page.value("ts-view.data")["resolution"], "daily")
        server, page = loaded_ts(daily=False)
        self.assertEqual(page.value("ts-view.data")["resolution"], "raw")
        page.set("ts-daily.value", True)
        self.assertEqual(page.value("ts-view.data")["resolution"], "daily")
        page.set("ts-daily.value", False)
        self.assertEqual(page.value("ts-view.data")["resolution"], "raw")
        zoom_to(page, "2021-08-10 00:00:00", "2021-08-12 06:00:00")
        self.assertEqual(page.value("ts-view.data")["resolution"], "raw")
        server.force, server.force_only = ERROR_500, "daily"
        page.set("ts-daily.value", True)         # fails: still raw, the switch goes back
        self.assertEqual(page.value("ts-view.data")["resolution"], "raw")
        self.assertIs(page.value("ts-daily.value"), False)

    def test_year_band_leaves_empty_raw_figure_alone(self):
        """the year slider does not patch a band over the no-data annotation of an empty raw time series"""
        real = callbacks.raw_view

        def no_series(*args, **kwargs):
            raw_result, thinned = real(*args, **kwargs)
            return raw_result, dataclasses.replace(thinned, series=[])

        with mock.patch.object(callbacks, "raw_view", no_series):
            _, page = loaded_ts(daily=False, period=YEAR)
            before = page.value("ts-graph.figure")
            self.assertEqual(page.value("ts-view.data")["keys"], [])
            page.set("year.value", 2022)
        fig = page.value("ts-graph.figure")
        self.assertEqual(fig, before)
        self.assertEqual(fig["layout"]["annotations"][0]["text"], texts.TS_EMPTY)

    def test_raw_error_during_load(self):
        """an API error on the raw part of a load is shown and nothing is loaded"""
        server = support.api()
        page = support.open_page(support.api_url(server))
        page.set("station.value", "QAA2017-03")
        page.set("ts-daily.value", False)
        server.force, server.force_only = ERROR_500, "raw"
        page.click("load")
        self.assertIn("Database unavailable.", page.text("message.children"))
        self.assertIsNone(page.value("data.data"))

    def test_uirevision_changes_with_load_only(self):
        """a new Load changes the figure's uirevision (resets the zoom); toggle and zoom keep it"""
        _, page = loaded_ts()
        first = revision(page)
        page.set("ts-daily.value", False)
        self.assertEqual(revision(page), first)
        zoom_to(page, "2021-08-03 00:00:00", "2021-08-04 00:00:00")
        self.assertEqual(revision(page), first)
        page.set("ts-daily.value", True)
        self.assertEqual(revision(page), first)
        page.click("load")
        self.assertNotEqual(revision(page), first)


class HelpersTest(unittest.TestCase):

    def test_bin_text(self):
        """bin widths are shown as seconds, minutes, hours or days"""
        self.assertEqual([callbacks.bin_text(s) for s in (30, 900, 3540, 21600, 86400, 172800, 604800)],
                         ["30 s", "15 min", "59 min", "6 h", "24 h", "2 d", "7 d"])

    def test_parse_time_and_zoom_target(self):
        """Plotly axis strings are read as UTC in their usual forms; other relayouts are ignored"""
        utc = dt.timezone.utc
        self.assertEqual(callbacks.parse_time("2021-08-03 12:34:56.789"),
                         dt.datetime(2021, 8, 3, 12, 34, 56, 789000, tzinfo=utc))
        self.assertEqual(callbacks.parse_time("2021-08-03T12:34:56Z"),
                         dt.datetime(2021, 8, 3, 12, 34, 56, tzinfo=utc))
        self.assertEqual(callbacks.parse_time("2021-08-03"), dt.datetime(2021, 8, 3, tzinfo=utc))
        self.assertIsNone(callbacks.parse_time("x"))
        self.assertIsNone(callbacks.parse_time(5))
        self.assertEqual(callbacks.zoom_target({"xaxis.range": ["2021-08-03", "2021-08-04"]}),
                         (dt.datetime(2021, 8, 3, tzinfo=utc), dt.datetime(2021, 8, 4, tzinfo=utc)))
        self.assertEqual(callbacks.zoom_target({"xaxis.autorange": True}), "overview")
        self.assertIsNone(callbacks.zoom_target({"autosize": True}))


if __name__ == "__main__":
    unittest.main()
