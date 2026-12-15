"""Unit tests of the shared settings loader core/settings.py (PLAN_settings-layout T1): the
required MDB_API_BASE_URL, the URL forms, every parser's errors, the old variable names, secret
values never in a message or repr, the shared defaults and an app's own defaults and variables
(the apps' tables are tested in tests/<app>/unit/test_config.py). Each test's docstring is its
name in the test output ("unit: settings: <docstring>")."""
import dataclasses
import datetime
import unittest

import support  # noqa: F401

from core import settings

URL = "http://mdb.example/mdb"
SECRET = "s3cr3t-T0ken"


@dataclasses.dataclass(frozen=True)
class AppSettings(settings.ApiSettings):
    """An app's settings: its own default of a shared variable and its own variables."""
    mdb_api_max_parallel: int = 4
    app_years: int = 10
    app_earliest: datetime.date = datetime.date(1960, 8, 1)


APP_VARIABLES = {**settings.SHARED, "APP_YEARS": ("app_years", settings.positive_int),
                 "APP_EARLIEST": ("app_earliest", settings.date)}


def load(env, cls=settings.ApiSettings, variables=settings.SHARED):
    return settings.load(cls, variables, env)


def error(env, cls=settings.ApiSettings, variables=settings.SHARED) -> str:
    try:
        load(env, cls, variables)
    except settings.ConfigError as e:
        return str(e)
    raise AssertionError(f"no ConfigError for {env}")


class SettingsTest(unittest.TestCase):

    def test_required(self):
        """MDB_API_BASE_URL is required; unset, empty or blank it is a configuration error"""
        for env in ({}, {"MDB_API_BASE_URL": ""}, {"MDB_API_BASE_URL": "   "}):
            with self.subTest(env=env):
                self.assertEqual(error(env), "MDB_API_BASE_URL is not set")

    def test_url_forms(self):
        """MDB_API_BASE_URL: the root; a trailing "/", "/api/v1" or "/api/v2" is stripped"""
        for value in (URL, URL + "/", URL + "/api/v1", URL + "/api/v1/", URL + "/api/v2", " " + URL + " "):
            with self.subTest(value=value):
                self.assertEqual(load({"MDB_API_BASE_URL": value}).mdb_api_base_url, URL)
        self.assertEqual(load({"MDB_API_BASE_URL": "https://h:8099"}).mdb_api_base_url, "https://h:8099")

    def test_url_errors(self):
        """MDB_API_BASE_URL must be an http(s) URL without a query or fragment"""
        for value, reason in [("data02/mdb", "must be an http(s) URL"), ("ftp://h/mdb", "must be an http(s) URL"),
                              ("http:///mdb", "must be an http(s) URL"),
                              ("http://h/mdb?x=1", "must not have a query or fragment"),
                              ("http://h/mdb#a", "must not have a query or fragment")]:
            with self.subTest(value=value):
                message = error({"MDB_API_BASE_URL": value})
                self.assertTrue(message.startswith(f"MDB_API_BASE_URL={value!r} {reason}"), message)

    def test_defaults(self):
        """with only MDB_API_BASE_URL set, the shared defaults hold"""
        s = load({"MDB_API_BASE_URL": URL})
        self.assertEqual(
            (s.mdb_api_token, s.mdb_api_timeout_s, s.mdb_api_max_retries, s.mdb_api_backoff_s,
             s.mdb_api_max_parallel, s.mdb_api_daily_chunk_years, s.mdb_api_raw_chunk_years,
             s.dataforsyningen_token, s.log_level),
            ("", 30.0, 2, 0.5, 2, 3, 1, "", "INFO"))

    def test_values(self):
        """every shared variable is read (blank around values ignored, LOG_LEVEL in any case)"""
        s = load({"MDB_API_BASE_URL": URL, "MDB_API_TOKEN": " abc ", "MDB_API_TIMEOUT_S": "12.5",
                  "MDB_API_MAX_RETRIES": "0", "MDB_API_BACKOFF_S": "0", "MDB_API_MAX_PARALLEL": "3",
                  "MDB_API_DAILY_CHUNK_YEARS": "5", "MDB_API_RAW_CHUNK_YEARS": "2",
                  "DATAFORSYNINGEN_TOKEN": "map", "LOG_LEVEL": "warning"})
        self.assertEqual(
            (s.mdb_api_token, s.mdb_api_timeout_s, s.mdb_api_max_retries, s.mdb_api_backoff_s,
             s.mdb_api_max_parallel, s.mdb_api_daily_chunk_years, s.mdb_api_raw_chunk_years,
             s.dataforsyningen_token, s.log_level),
            ("abc", 12.5, 0, 0.0, 3, 5, 2, "map", "WARNING"))

    def test_empty_is_default(self):
        """an empty value counts as not set: the default applies"""
        s = load({"MDB_API_BASE_URL": URL, "MDB_API_TIMEOUT_S": "", "LOG_LEVEL": " ", "MDB_API_TOKEN": ""})
        self.assertEqual((s.mdb_api_timeout_s, s.log_level, s.mdb_api_token), (30.0, "INFO", ""))

    def test_parser_errors(self):
        """each parser's error names the variable, its value and the reason"""
        cases = [
            ("MDB_API_TIMEOUT_S", "0", "must be more than 0"),
            ("MDB_API_TIMEOUT_S", "x", "must be a number (seconds)"),
            ("MDB_API_TIMEOUT_S", "nan", "must be a finite number (seconds)"),
            ("MDB_API_BACKOFF_S", "-1", "must be 0 or more"),
            ("MDB_API_MAX_RETRIES", "-1", "must be 0 or more"),
            ("MDB_API_MAX_RETRIES", "1.5", "must be a whole number"),
            ("MDB_API_MAX_PARALLEL", "0", "must be 1 or more"),
            ("MDB_API_DAILY_CHUNK_YEARS", "two", "must be a whole number"),
            ("MDB_API_RAW_CHUNK_YEARS", "0", "must be 1 or more"),
            ("LOG_LEVEL", "verbose", "must be one of DEBUG, INFO, WARNING, ERROR"),
        ]
        for var, value, reason in cases:
            with self.subTest(var=var, value=value):
                self.assertEqual(error({"MDB_API_BASE_URL": URL, var: value}), f"{var}={value!r} {reason}")
        self.assertIn("APP_EARLIEST='1960' must be a date YYYY-MM-DD",
                      error({"MDB_API_BASE_URL": URL, "APP_EARLIEST": "1960"}, AppSettings, APP_VARIABLES))

    def test_every_problem(self):
        """one error names every problem, old names first, then the table's order"""
        message = error({"MDB_API_MAX_PARALLEL": "0", "LOG_LEVEL": "x", "DEBUG": "True"})
        self.assertEqual(message.split("; "), [
            "DEBUG is no longer read: use LOG_LEVEL=DEBUG (default INFO)",
            "MDB_API_BASE_URL is not set",
            "MDB_API_MAX_PARALLEL='0' must be 1 or more",
            "LOG_LEVEL='x' must be one of DEBUG, INFO, WARNING, ERROR",
        ])

    def test_old_names(self):
        """each old variable name, set, is a configuration error naming its replacement; empty it is ignored"""
        replacement = {
            "BACKEND_API_BASE_URL": "use MDB_API_BASE_URL (the root, without /api/v1)",
            "BACKEND_API_TIMEOUT_SECONDS": "use MDB_API_TIMEOUT_S",
            "BACKEND_API_MAX_RETRIES": "use MDB_API_MAX_RETRIES",
            "BACKEND_API_BACKOFF_FACTOR": "use MDB_API_BACKOFF_S",
            "BACKEND_API_MAX_PARALLEL": "use MDB_API_MAX_PARALLEL",
            "BACKEND_API_RAW_CHUNK_YEARS": "use MDB_API_RAW_CHUNK_YEARS",
            "BACKEND_API_DAILY_CHUNK_YEARS": "use MDB_API_DAILY_CHUNK_YEARS",
            "DOWNLOAD_TIME_BUDGET_S": "use NUKI_DOWNLOAD_TIME_BUDGET_S",
            "MDB_API_CHUNK_YEARS": "use MDB_API_DAILY_CHUNK_YEARS",
            "DEBUG": "use LOG_LEVEL=DEBUG",
            "APP_ENV": "no env file is read",
        }
        self.assertEqual(set(replacement), set(settings.REMOVED))
        for var, text in replacement.items():
            with self.subTest(var=var):
                message = error({"MDB_API_BASE_URL": URL, var: "1"})
                self.assertTrue(message.startswith(f"{var} is no longer read: {text}"), message)
                self.assertEqual(load({"MDB_API_BASE_URL": URL, var: ""}).mdb_api_base_url, URL)

    def test_unknown_ignored(self):
        """variables the table does not name (APP, a stale INFLUXDB_*) are ignored"""
        s = load({"MDB_API_BASE_URL": URL, "APP": "nuki", "INFLUXDB_URL": "http://old:8086", "INFLUXDB_TOKEN": "t"})
        self.assertEqual(s.mdb_api_base_url, URL)

    def test_secrets(self):
        """the values of MDB_API_TOKEN and DATAFORSYNINGEN_TOKEN never appear in an error or in repr"""
        for var in ("MDB_API_TOKEN", "DATAFORSYNINGEN_TOKEN"):
            with self.subTest(var=var):
                message = error({"MDB_API_BASE_URL": URL, var: SECRET + " x"})
                self.assertEqual(message, f"{var} must not contain spaces")
                self.assertNotIn(SECRET, message)
        s = load({"MDB_API_BASE_URL": URL, "MDB_API_TOKEN": SECRET, "DATAFORSYNINGEN_TOKEN": SECRET + "2"})
        self.assertEqual((s.mdb_api_token, s.dataforsyningen_token), (SECRET, SECRET + "2"))
        self.assertNotIn(SECRET, repr(s))
        self.assertNotIn(SECRET, str(s))
        self.assertIn("mdb_api_base_url=", repr(s))

    def test_frozen(self):
        """the settings are frozen"""
        s = load({"MDB_API_BASE_URL": URL})
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s.mdb_api_timeout_s = 1.0

    def test_app_settings(self):
        """an app's settings: its own default of a shared variable, its own variables, the shared ones"""
        s = load({"MDB_API_BASE_URL": URL}, AppSettings, APP_VARIABLES)
        self.assertEqual((s.mdb_api_max_parallel, s.app_years, s.app_earliest, s.mdb_api_timeout_s),
                         (4, 10, datetime.date(1960, 8, 1), 30.0))
        s = load({"MDB_API_BASE_URL": URL, "MDB_API_MAX_PARALLEL": "1", "APP_YEARS": "7",
                  "APP_EARLIEST": "1967-08-01"}, AppSettings, APP_VARIABLES)
        self.assertEqual((s.mdb_api_max_parallel, s.app_years, s.app_earliest), (1, 7, datetime.date(1967, 8, 1)))
        self.assertIsInstance(s, settings.ApiSettings)


if __name__ == "__main__":
    unittest.main()
