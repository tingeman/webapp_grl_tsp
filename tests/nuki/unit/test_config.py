"""Unit tests of nuki's settings (apps/nuki/config.py on core/settings.py): nuki's defaults and
variables, config.settings loaded from the environment on first use, stale INFLUXDB_* variables
(the production env file used to set them) ignored, and app.py stopping on a configuration
error. Each test's docstring is its name in the test output ("unit: config: <docstring>")."""
import os
import subprocess
import sys
import unittest
from unittest import mock

from support import APP_DIR, config

URL = "http://mdb.example/mdb"
STALE = {"INFLUXDB_URL": "http://old:8086", "INFLUXDB_TOKEN": "t", "INFLUXDB_ORG": "o"}


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        """with only MDB_API_BASE_URL set, nuki's defaults hold (2 in parallel, the NUKI-SIS-M masts, 75 s download budget)"""
        s = config.load({"MDB_API_BASE_URL": URL})
        self.assertEqual(
            (s.mdb_api_base_url, s.mdb_api_timeout_s, s.mdb_api_max_retries, s.mdb_api_backoff_s,
             s.mdb_api_max_parallel, s.mdb_api_daily_chunk_years, s.mdb_api_raw_chunk_years,
             s.nuki_station_pattern, s.nuki_download_time_budget_s, s.dataforsyningen_token,
             s.mdb_api_token, s.log_level),
            (URL, 30.0, 2, 0.5, 2, 3, 1, r"^NUKI-SIS-M[0-9]+$", 75.0, "", "", "INFO"))

    def test_v1_url(self):
        """the old URL form .../mdb/api/v1 is accepted in MDB_API_BASE_URL and stripped to the root"""
        self.assertEqual(config.load({"MDB_API_BASE_URL": URL + "/api/v1/"}).mdb_api_base_url, URL)

    def test_station_pattern(self):
        """NUKI_STATION_PATTERN is read; an invalid regular expression is a configuration error naming it"""
        s = config.load({"MDB_API_BASE_URL": URL, "NUKI_STATION_PATTERN": "QAA.*"})
        self.assertEqual(s.nuki_station_pattern, "QAA.*")
        with self.assertRaises(config.ConfigError) as cm:
            config.load({"MDB_API_BASE_URL": URL, "NUKI_STATION_PATTERN": "NUKI-(["})
        self.assertIn("NUKI_STATION_PATTERN='NUKI-([' is not a valid regular expression", str(cm.exception))

    def test_old_names(self):
        """the old names (BACKEND_API_*, DOWNLOAD_TIME_BUDGET_S, DEBUG, APP_ENV) are configuration errors naming the new ones"""
        env = {"MDB_API_BASE_URL": URL, "DOWNLOAD_TIME_BUDGET_S": "60", "DEBUG": "False",
               "APP_ENV": "production", "BACKEND_API_BASE_URL": URL + "/api/v1"}
        with self.assertRaises(config.ConfigError) as cm:
            config.load(env)
        message = str(cm.exception)
        for text in ("DOWNLOAD_TIME_BUDGET_S is no longer read: use NUKI_DOWNLOAD_TIME_BUDGET_S",
                     "DEBUG is no longer read: use LOG_LEVEL", "APP_ENV is no longer read",
                     "BACKEND_API_BASE_URL is no longer read: use MDB_API_BASE_URL (the root, without /api/v1)"):
            self.assertIn(text, message)

    def test_stale_influxdb_variables(self):
        """settings load with stale INFLUXDB_URL/TOKEN/ORG variables and have no influxdb fields"""
        s = config.load({"MDB_API_BASE_URL": URL, **STALE})
        self.assertFalse(any(name.startswith("influxdb") for name in vars(s)))

    def test_settings_on_first_use(self):
        """config.settings is loaded from os.environ when first used, then kept"""
        saved = config.__dict__.pop("settings", None)
        if saved is not None:
            self.addCleanup(setattr, config, "settings", saved)
        else:
            self.addCleanup(config.__dict__.pop, "settings", None)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MDB_API_", "NUKI_"))}
        env.update({"MDB_API_BASE_URL": URL + "/", "MDB_API_MAX_PARALLEL": "3"})
        with mock.patch.dict(os.environ, env, clear=True):
            s = config.settings
        self.assertEqual((s.mdb_api_base_url, s.mdb_api_max_parallel), (URL, 3))
        self.assertIs(config.settings, s)

    def test_app_stops_on_config_error(self):
        """importing app.py with only the old BACKEND_API_BASE_URL logs one "Configuration error" line naming it and exits with code 3, no traceback"""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MDB_API_", "NUKI_"))}
        env.update({"BACKEND_API_BASE_URL": URL + "/api/v1", "MDB_API_TOKEN": "s3cret-token"})
        r = subprocess.run([sys.executable, "-c", "import app"], cwd=APP_DIR, env=env,
                           capture_output=True, text=True, timeout=120)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 3, out)
        self.assertIn("Configuration error: BACKEND_API_BASE_URL is no longer read: use MDB_API_BASE_URL", out)
        self.assertIn("MDB_API_BASE_URL is not set", out)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("s3cret-token", out)
        self.assertEqual(len([line for line in out.splitlines() if "Configuration error" in line]), 1, out)


if __name__ == "__main__":
    unittest.main()
