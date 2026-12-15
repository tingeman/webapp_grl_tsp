"""Unit tests of the API token (R27, PLAN_settings-layout T2) in the shared client
core/mdb/api_client.py, with nuki's settings, against the stub monitoring_db API
(tests/nuki/fake_api.py, which records the request headers and can require a token): the
Authorization header with MDB_API_TOKEN and without it, a 401/403 as the normal API error with
the "refused access" text, and the token absent from errors, logs and repr. Each test's
docstring is its name in the test output ("unit: api_token: <docstring>")."""
import datetime as dt
import logging
from unittest import mock

from support import ApiTestCase, closed_port, config
from core.mdb.api_client import ApiError, Client
from v2 import texts

TOKEN = "s3cret-Token_value.42"
NOW = dt.datetime(2026, 11, 15, 12, 0, tzinfo=dt.timezone.utc)
TEKBOX_M6 = "deveui:feedbeefcafe0002"
FORBIDDEN = (403, {"error": {"code": "READ_NOT_ALLOWED", "message": "This token may not read data.", "details": {}}})


class TokenTestCase(ApiTestCase):
    def client(self, token=None):
        """A client from nuki's settings (MDB_API_TOKEN = token, if given) on the stub."""
        if token is not None:
            self.set_settings(mdb_api_token=token)
        return Client(**config.client_args(config.settings), start_thread=lambda target: None)

    def every_call(self, c):
        """One request of each kind: v1 metadata, v2 metadata, /daily, /raw."""
        c.metadata_v1()
        c.metadata_v2("NUKI-SIS-M6")
        c.daily(TEKBOX_M6, "2026-09-01", "2026-09-01", now=NOW)
        c.raw(TEKBOX_M6, "2026-09-01", "2026-09-01", now=NOW)

    def refused(self, c, call):
        """(ApiError, log text) of a call that fails; asserts the token is in neither."""
        logs = mock.MagicMock()
        handler = logging.Handler()
        handler.emit = logs
        lg = logging.getLogger("nuki.v2.api")
        lg.addHandler(handler)
        self.addCleanup(lg.removeHandler, handler)
        with self.assertRaises(ApiError) as cm:
            call(c)
        text = " ".join(r.args[0].getMessage() for r in logs.call_args_list)
        for where in (str(cm.exception), cm.exception.reason, repr(cm.exception), text):
            self.assertNotIn(TOKEN, where)
        return cm.exception, text


class HeaderTest(TokenTestCase):
    def test_header_sent(self):
        """with MDB_API_TOKEN every request (v1 and v2 metadata, /daily, /raw) carries Authorization: Bearer <token>"""
        self.every_call(self.client(TOKEN))
        self.assertEqual(len(self.server.headers), 4)
        for headers in self.server.headers:
            self.assertEqual(headers.get("authorization"), f"Bearer {TOKEN}")

    def test_no_header(self):
        """without MDB_API_TOKEN (the default, or empty) no request carries an Authorization header"""
        self.assertEqual(config.settings.mdb_api_token, "")
        self.every_call(self.client())
        self.every_call(Client(self.root_url, token=""))
        self.assertEqual(len(self.server.headers), 8)
        for headers in self.server.headers:
            self.assertNotIn("authorization", headers)

    def test_client_args(self):
        """config.client_args passes MDB_API_TOKEN to the client as token"""
        self.assertEqual(config.client_args(config.load({"MDB_API_BASE_URL": self.root_url,
                                                         "MDB_API_TOKEN": TOKEN}))["token"], TOKEN)
        self.assertEqual(config.client_args(config.settings)["token"], "")

    def test_same_requests(self):
        """the token changes no request: the same paths and parameters with and without it"""
        self.every_call(self.client())
        without = list(self.server.requests)
        self.server.requests.clear()
        self.every_call(self.client(TOKEN))
        self.assertEqual(self.server.requests, without)

    def test_token_required(self):
        """a stub that requires the token answers the client with the token and refuses the one without"""
        self.server.token = TOKEN
        self.every_call(self.client(TOKEN))
        with self.assertRaises(ApiError):
            Client(self.root_url).metadata_v1()


class RefusedTest(TokenTestCase):
    def test_401_without_token(self):
        """a 401 (token required, none sent) is the normal API error: the refused-access text, one request, one WARNING"""
        self.server.token = TOKEN
        with self.assertLogs("nuki.v2.api", level="WARNING") as logs:
            with self.assertRaises(ApiError) as cm:
                self.client().metadata_v1()
        self.assertEqual(str(cm.exception), texts.API_REFUSED)
        self.assertIn("HTTP 401 UNAUTHORIZED", cm.exception.reason)
        self.assertIn("no token was sent", cm.exception.reason)
        self.assertEqual((len(self.server.requests), len(logs.records)), (1, 1))
        self.assertIn("refused access", logs.output[0])

    def test_401_wrong_token(self):
        """a 401 for a token that is not valid: the refused-access text; the token is not in the error, its reason, the log or repr"""
        self.server.token = "the-right-one"
        e, log = self.refused(self.client(TOKEN), lambda c: c.daily(TEKBOX_M6, "2026-09-01", "2026-09-01", now=NOW))
        self.assertEqual(str(e), texts.API_REFUSED)
        self.assertIn("a token was sent", e.reason)
        self.assertIn("HTTP 401", log)

    def test_403(self):
        """a 403 (READ_NOT_ALLOWED) on /raw is the normal API error with the refused-access text"""
        self.server.force = FORBIDDEN
        e, _log = self.refused(self.client(TOKEN), lambda c: c.raw(TEKBOX_M6, "2026-09-01", "2026-09-01", now=NOW))
        self.assertEqual(str(e), texts.API_REFUSED)
        self.assertIn("HTTP 403 READ_NOT_ALLOWED", e.reason)

    def test_404_unchanged(self):
        """a 404 with a token (e.g. a station outside its scope) stays the API error with the API's message"""
        with self.assertRaises(ApiError) as cm:
            self.client(TOKEN).daily("deveui:0000000000000000", "2026-09-01", "2026-09-01", now=NOW)
        self.assertEqual(str(cm.exception),
                         texts.API_ERROR.format(detail="Recording device not found. (DEVEUI_NOT_FOUND, HTTP 404)"))

    def test_echoed_token_hidden(self):
        """an API answer that echoes the token (it should not) does not put it into the error or the log"""
        self.server.force = (500, {"error": {"code": "INTERNAL_ERROR", "message": f"bad Bearer {TOKEN}", "details": {}}})
        e, log = self.refused(self.client(TOKEN), lambda c: c.metadata_v1())
        self.assertIn("***", e.reason)
        self.assertIn("***", log)

    def test_unreachable(self):
        """an unreachable API with a token: the unreachable text, the token in no error text"""
        c = Client(f"http://127.0.0.1:{closed_port()}/mdb", max_retries=0, token=TOKEN)
        e, _log = self.refused(c, lambda c: c.metadata_v1())
        self.assertEqual(str(e), texts.API_UNREACHABLE)


class ReprTest(TokenTestCase):
    def test_repr(self):
        """repr of the client and of the settings shows whether a token is set, never the token"""
        c = self.client(TOKEN)
        self.assertNotIn(TOKEN, repr(c))
        self.assertIn("token=set", repr(c))
        self.assertIn("token=none", repr(Client(self.root_url)))
        self.assertNotIn(TOKEN, repr(config.settings))
