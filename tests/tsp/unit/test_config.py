import datetime
import unittest

import support  # noqa: F401

import config

URL = "http://data02.example/mdb"


class ConfigTest(unittest.TestCase):

    def test_defaults(self):
        """settings with only MDB_API_BASE_URL set use the documented defaults"""
        s = config.load({"MDB_API_BASE_URL": URL + "/"})
        self.assertEqual(s.mdb_api_base_url, URL)   # trailing slash removed
        self.assertEqual(s.mdb_api_timeout_s, 30.0)
        self.assertEqual(s.mdb_api_max_parallel, 4)
        self.assertEqual(s.mdb_api_daily_chunk_years, 3)
        self.assertEqual(s.mdb_api_raw_chunk_years, 1)
        self.assertEqual(s.mdb_api_max_retries, 2)
        self.assertEqual(s.mdb_api_backoff_s, 0.5)
        self.assertEqual((s.mdb_api_token, s.dataforsyningen_token, s.log_level), ("", "", "INFO"))
        self.assertEqual(s.tsp_default_years, 10)
        self.assertEqual(s.tsp_earliest, datetime.date(1960, 8, 1))

    def test_values(self):
        """settings read every variable from the environment"""
        s = config.load({
            "MDB_API_BASE_URL": URL, "MDB_API_TIMEOUT_S": "12.5", "MDB_API_MAX_PARALLEL": "2",
            "MDB_API_DAILY_CHUNK_YEARS": "2", "MDB_API_RAW_CHUNK_YEARS": "4", "MDB_API_BACKOFF_S": "0",
            "TSP_DEFAULT_YEARS": "7", "TSP_EARLIEST": "1967-08-01", "LOG_LEVEL": "debug",
        })
        self.assertEqual(
            (s.mdb_api_timeout_s, s.mdb_api_max_parallel, s.mdb_api_daily_chunk_years,
             s.mdb_api_raw_chunk_years, s.mdb_api_backoff_s, s.tsp_default_years, s.tsp_earliest, s.log_level),
            (12.5, 2, 2, 4, 0.0, 7, datetime.date(1967, 8, 1), "DEBUG"))

    def test_raw_chunk_years_invalid(self):
        """MDB_API_RAW_CHUNK_YEARS must be a whole number of 1 or more; empty means the default"""
        for value in ("0", "-1", "1.5", "two"):
            with self.subTest(value=value):
                with self.assertRaises(config.ConfigError) as cm:
                    config.load({"MDB_API_BASE_URL": URL, "MDB_API_RAW_CHUNK_YEARS": value})
                self.assertIn("MDB_API_RAW_CHUNK_YEARS", str(cm.exception))
        s = config.load({"MDB_API_BASE_URL": URL, "MDB_API_RAW_CHUNK_YEARS": " "})
        self.assertEqual(s.mdb_api_raw_chunk_years, 1)

    def test_max_retries(self):
        """MDB_API_MAX_RETRIES: a whole number of 0 or more (0: no retries), else a configuration error; client_args maps the MDB_API_* settings to the shared client"""
        self.assertEqual(config.load({"MDB_API_BASE_URL": URL, "MDB_API_MAX_RETRIES": "0"}).mdb_api_max_retries, 0)
        for value in ("-1", "1.5", "two"):
            with self.subTest(value=value):
                with self.assertRaises(config.ConfigError) as cm:
                    config.load({"MDB_API_BASE_URL": URL, "MDB_API_MAX_RETRIES": value})
                self.assertIn("MDB_API_MAX_RETRIES", str(cm.exception))
        s = config.load({"MDB_API_BASE_URL": URL, "MDB_API_MAX_RETRIES": "3", "MDB_API_TIMEOUT_S": "9",
                         "MDB_API_MAX_PARALLEL": "2", "MDB_API_DAILY_CHUNK_YEARS": "4", "MDB_API_RAW_CHUNK_YEARS": "2",
                         "MDB_API_BACKOFF_S": "0.25"})
        self.assertEqual(config.client_args(s), {
            "base_url": URL, "timeout_s": 9.0, "max_retries": 3, "backoff_factor": 0.25, "max_parallel": 2,
            "daily_chunk_years": 4, "raw_chunk_years": 2, "base_url_name": "MDB_API_BASE_URL", "token": ""})

    def test_errors(self):
        """settings name every missing or invalid variable in one error"""
        for env, expected in [
            ({}, ["MDB_API_BASE_URL is not set"]),
            ({"MDB_API_BASE_URL": "  "}, ["MDB_API_BASE_URL is not set"]),
            ({"MDB_API_BASE_URL": "data02/mdb", "MDB_API_MAX_PARALLEL": "0",
              "TSP_EARLIEST": "1960"},
             ["MDB_API_BASE_URL", "MDB_API_MAX_PARALLEL", "TSP_EARLIEST"]),
        ]:
            with self.subTest(env=env):
                with self.assertRaises(config.ConfigError) as cm:
                    config.load(env)
                for text in expected:
                    self.assertIn(text, str(cm.exception))

    def test_old_chunk_years(self):
        """MDB_API_CHUNK_YEARS (renamed) is a configuration error naming MDB_API_DAILY_CHUNK_YEARS"""
        with self.assertRaises(config.ConfigError) as cm:
            config.load({"MDB_API_BASE_URL": URL, "MDB_API_CHUNK_YEARS": "3"})
        self.assertEqual(str(cm.exception), "MDB_API_CHUNK_YEARS is no longer read: use MDB_API_DAILY_CHUNK_YEARS")


if __name__ == "__main__":
    unittest.main()
