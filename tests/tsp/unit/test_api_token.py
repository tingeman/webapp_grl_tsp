"""The API token (R27, PLAN_settings-layout T2) in tsp: the v1 page's own client
(apps/tsp/v1/api_client.py) and the tab page's shared client (core/mdb/api_client.py via
config.client_args), against the fake API (tests/tsp/fake_api.py, which records the request
headers and can require a token): the Authorization header with MDB_API_TOKEN and without
it, a 401/403 as the normal API error with the "refused access" text on both pages, and the
token absent from errors, logs and repr."""
import datetime as dt
import json
import logging
import unittest

import support

from support import TabPage
from tabpage_browser import text_of

from v1 import api_client
import config
from v1 import texts
from core.mdb import api_client as mdb_api
from core.mdb import texts as mdb_texts

TOKEN = "s3cret-Token_value.42"
QAA = {"station": "QAA2017-03", "serial": "A522C4"}
NOW = dt.datetime(2026, 11, 10, 9, 30, 15, tzinfo=dt.timezone.utc)
FORBIDDEN = (403, {"error": {"code": "READ_NOT_ALLOWED", "message": "This token may not read data.", "details": {}}})


class Captured(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def captured(test, name):
    """The log lines of logger ``name`` until the end of the test."""
    handler = Captured()
    lg = logging.getLogger(name)
    lg.addHandler(handler)
    test.addCleanup(lg.removeHandler, handler)
    return handler.lines


def v1_client(server, **env):
    return api_client.Client.from_settings(support.settings(support.api_url(server), **env))


def tabs_client(server, **env):
    return mdb_api.Client(**config.client_args(support.settings(support.api_url(server), **env)),
                          start_thread=lambda target: None)


class V1ClientTest(unittest.TestCase):
    def test_header_sent(self):
        """v1 client: with MDB_API_TOKEN the metadata, /daily and /raw requests carry Authorization: Bearer <token>"""
        server = support.api()
        c = v1_client(server, MDB_API_TOKEN=TOKEN)
        c.metadata()
        c.daily(QAA, dt.date(2021, 9, 1), dt.date(2021, 9, 2), now=NOW)
        c.raw(QAA, dt.date(2021, 9, 1), dt.date(2021, 9, 1), now=NOW)
        self.assertEqual(len(server.headers), 3)
        for headers in server.headers:
            self.assertEqual(headers.get("authorization"), f"Bearer {TOKEN}")

    def test_no_header(self):
        """v1 client: without MDB_API_TOKEN no request carries an Authorization header"""
        server = support.api()
        c = v1_client(server)
        c.metadata()
        c.daily(QAA, dt.date(2021, 9, 1), dt.date(2021, 9, 2), now=NOW)
        self.assertEqual(len(server.headers), 2)
        for headers in server.headers:
            self.assertNotIn("authorization", headers)

    def test_same_requests(self):
        """v1 client: the token changes no request (the same paths and parameters with and without it)"""
        server = support.api()
        v1_client(server).daily(QAA, dt.date(2019, 9, 1), dt.date(2021, 9, 2), now=NOW)
        without = sorted(server.requests, key=lambda r: r[1]["start"])
        server.reset()
        v1_client(server, MDB_API_TOKEN=TOKEN).daily(QAA, dt.date(2019, 9, 1), dt.date(2021, 9, 2), now=NOW)
        self.assertEqual(sorted(server.requests, key=lambda r: r[1]["start"]), without)

    def test_401(self):
        """v1 client: a 401 (token required; none, or a wrong one, sent) is ApiError with the refused-access text and one WARNING without the token"""
        server = support.api()
        server.token = "the-right-one"
        lines = captured(self, "tsp.api")
        for env, sent in (({}, "no token was sent"), ({"MDB_API_TOKEN": TOKEN}, "a token was sent")):
            with self.subTest(sent=sent):
                with self.assertRaises(api_client.ApiError) as cm:
                    v1_client(server, **env).metadata()
                self.assertEqual(str(cm.exception), texts.API_REFUSED)
                self.assertIn("HTTP 401 UNAUTHORIZED", cm.exception.reason)
                self.assertIn(sent, cm.exception.reason)
                self.assertNotIn(TOKEN, cm.exception.reason)
        self.assertEqual(len(lines), 2)
        self.assertNotIn(TOKEN, " ".join(lines))

    def test_403(self):
        """v1 client: a 403 on /daily is ApiError with the refused-access text; the token is in no error or log line"""
        server = support.api()
        server.force, server.force_only = FORBIDDEN, "daily"
        lines = captured(self, "tsp.api")
        with self.assertRaises(api_client.ApiError) as cm:
            v1_client(server, MDB_API_TOKEN=TOKEN).daily(QAA, dt.date(2021, 9, 1), dt.date(2021, 9, 2), now=NOW)
        self.assertEqual(str(cm.exception), texts.API_REFUSED)
        self.assertIn("READ_NOT_ALLOWED", cm.exception.reason)
        for text in [str(cm.exception), cm.exception.reason, repr(cm.exception), *lines]:
            self.assertNotIn(TOKEN, text)

    def test_echoed_token_hidden(self):
        """v1 client: an API answer that echoes the token (it should not) does not put it into the error or the log"""
        server = support.api()
        server.force = (500, {"error": {"code": "INTERNAL_ERROR", "message": f"bad Bearer {TOKEN}", "details": {}}})
        lines = captured(self, "tsp.api")
        with self.assertRaises(api_client.ApiError) as cm:
            v1_client(server, MDB_API_TOKEN=TOKEN).metadata()
        self.assertIn("***", cm.exception.reason)
        for text in [str(cm.exception), cm.exception.reason, *lines]:
            self.assertNotIn(TOKEN, text)

    def test_repr(self):
        """v1 client: repr shows whether a token is set, never the token"""
        server = support.api()
        self.assertNotIn(TOKEN, repr(v1_client(server, MDB_API_TOKEN=TOKEN)))
        self.assertIn("token=set", repr(v1_client(server, MDB_API_TOKEN=TOKEN)))
        self.assertIn("token=none", repr(v1_client(server)))


class TabsClientTest(unittest.TestCase):
    def test_header(self):
        """tab page client: config.client_args passes MDB_API_TOKEN; with it every request carries the header, without it none"""
        server = support.api()
        tabs_client(server, MDB_API_TOKEN=TOKEN).metadata_v1()
        tabs_client(server).metadata_v1()
        self.assertEqual([h.get("authorization") for h in server.headers], [f"Bearer {TOKEN}", None])

    def test_refused(self):
        """tab page client: a 401 is ApiError with the shared refused-access text, the token in no error text"""
        server = support.api()
        server.token = "the-right-one"
        with self.assertRaises(mdb_api.ApiError) as cm:
            tabs_client(server, MDB_API_TOKEN=TOKEN).metadata_v1()
        self.assertEqual(str(cm.exception), mdb_texts.API_REFUSED)
        self.assertNotIn(TOKEN, cm.exception.reason)
        self.assertNotIn(TOKEN, repr(tabs_client(server, MDB_API_TOKEN=TOKEN)))


class PagesTest(unittest.TestCase):
    def test_v1_page_refused(self):
        """v1 page: an API that requires a token the app does not send shows the station list's alert with the refused-access text, no crash"""
        server = support.api()
        server.token = TOKEN
        page = support.open_page(support.api_url(server))
        self.assertIn(texts.API_REFUSED, page.text("stations-message.children"))
        self.assertNotIn("Traceback", page.text("stations-message.children"))
        self.assertEqual(page.value("station.options"), [])

    def test_v1_page_with_token(self):
        """v1 page: with MDB_API_TOKEN set, an API that requires it serves the page and a load"""
        server = support.api()
        server.token = TOKEN
        page = support.open_page(support.api_url(server), MDB_API_TOKEN=TOKEN)
        page.set("station.value", "QAA2017-03")
        page.click("load")
        self.assertNotIn(texts.API_REFUSED, page.text("stations-message.children"))
        self.assertNotIn(texts.API_REFUSED, page.text("message.children"))
        self.assertTrue(support.requests_to(server, "daily"))
        self.assertTrue(all(h.get("authorization") == f"Bearer {TOKEN}" for h in server.headers))

    def test_tab_page_refused(self):
        """tab page: an API that refuses the token shows the station list's alert with the refused-access text, no station list, the token nowhere in the page"""
        server = support.api()
        server.token = "the-right-one"
        page = TabPage(server, MDB_API_TOKEN=TOKEN).visit("")
        self.assertIn(mdb_texts.API_REFUSED, text_of(page.props["masts-message.children"]))
        self.assertEqual(page.props["mast.options"], [])
        self.assertNotIn(TOKEN, json.dumps(page.props, default=str))
