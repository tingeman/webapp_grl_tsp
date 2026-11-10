"""The page through its callbacks (POST /app/tsp/_dash-update-component, as the browser does,
via tests/dash_page.py and the Flask test client), against the fake API: what a user sees
after choosing, loading and sliding, and which API requests that takes."""
import datetime as dt
import unittest

import support

import dash_page
import texts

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
        self.assertEqual(options, ["GIOS2023-07", "ILU16013T", "KAN-OBO-B", "KAN2005-01", "QAA2017-03"])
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
        server, page = loaded("GIOS2023-07", full=True)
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


if __name__ == "__main__":
    unittest.main()
