"""tsp's station rules (apps/tsp/stations.py), shared by the tab page and v1, and the module
layout that lets v1 be retired (PLAN_settings-layout T4b): no top-level module of apps/tsp/
except app.py imports the package v1; v1 takes the shared rules and texts from the top level."""
import ast
import json
import unittest

import support

import stations
import tabpage
import texts
from core.mdb import api_client as mdb_api
from core.mdb import texts as mdb_texts
from v1 import api_client as v1_api
from v1 import texts as v1_texts

BAD_META = {"stations": [{"id": 1}], "recording_devices": [{"id": 1}],
            "sensors": [{"relative_z": -1.0}],     # no id
            "timeseries": [{"sensor_id": 1, "name": "GroundTemperature"}]}


def metadata_fixture():
    return json.loads((support.FIXTURES / "metadata.json").read_text(encoding="utf-8"))


class _MetaClient:
    """Stands in for core.mdb.api_client.Client in catalogue(): metadata_v1() only."""
    def __init__(self, meta):
        self.meta = meta

    def metadata_v1(self):
        return self.meta


def imports_of(path) -> set:
    """The top-level names a module imports (``import a.b`` and ``from a.b import c``: "a")."""
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module.split(".")[0])
    return out


class StationsTest(unittest.TestCase):
    def test_same_rules_for_both_pages(self):
        """v1's station list (v1.api_client.stations) is the shared rules' result, unchanged"""
        meta = metadata_fixture()
        self.assertEqual(v1_api.stations(meta), stations.stations(meta))
        self.assertEqual([s["identifier"] for s in stations.stations(meta)],
                         ["GIOS-ITI", "GIOS-SIS", "ILU16013T", "KAN-OBO-B", "KAN2005-01",
                          "NUKI-SIS-M9", "QAA2017-03"])

    def test_unexpected_shape(self):
        """metadata of an unexpected shape: the shared client's ApiError (API_INVALID), one WARNING on tsp.api"""
        with self.assertLogs("tsp.api", level="WARNING") as logs:
            with self.assertRaises(mdb_api.ApiError) as cm:
                stations.stations(BAD_META)
        self.assertEqual((str(cm.exception), len(logs.records)), (mdb_texts.API_INVALID, 1))
        self.assertTrue(cm.exception.reason.startswith("metadata shape: "))

    def test_unexpected_shape_v1(self):
        """metadata of an unexpected shape on v1: v1's ApiError (its API_INVALID) with the same reason"""
        with self.assertLogs("tsp.api", level="WARNING") as logs:
            with self.assertRaises(v1_api.ApiError) as cm:
                v1_api.stations(BAD_META)
        self.assertEqual((str(cm.exception), len(logs.records)), (v1_texts.API_INVALID, 1))
        self.assertTrue(cm.exception.reason.startswith("metadata shape: "))

    def test_catalogue_unexpected_shape(self):
        """the tab page's station list on metadata of an unexpected shape raises the shared client's ApiError (API_INVALID)"""
        with self.assertLogs("tsp.api", level="WARNING"):
            with self.assertRaises(mdb_api.ApiError) as cm:
                tabpage.catalogue(_MetaClient(BAD_META))
        self.assertEqual(str(cm.exception), mdb_texts.API_INVALID)


class LayoutTest(unittest.TestCase):
    def test_no_v1_imports(self):
        """no module of apps/tsp/ outside v1/ imports the package v1, except app.py (its mount)"""
        modules = sorted(support.APP_DIR.glob("*.py"))
        self.assertIn("tabpage.py", [p.name for p in modules])
        offenders = [p.name for p in modules if p.name != "app.py" and "v1" in imports_of(p)]
        self.assertEqual(offenders, [])

    def test_shared_texts(self):
        """v1 shows the same title, subtitle and footer as the tab page (from the top-level texts.py)"""
        for name in ("TITLE", "SUBTITLE", "FOOTER"):
            self.assertIs(getattr(v1_texts, name), getattr(texts, name), name)


if __name__ == "__main__":
    unittest.main()
