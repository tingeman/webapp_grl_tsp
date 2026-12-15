"""The shared package core/mdb/ (PLAN_tsp-tabs T1) stands on its own: no module imports from an
app (apps/, or an app's top-level modules config, app, v2, v3), and every module imports
without app settings."""
import ast
import importlib
import unittest

import support

MDB_DIR = support.CORE_PARENT_DIR / "core" / "mdb"
APP_MODULES = {"apps", "app", "config", "v2", "v3"}


class ImportsTest(unittest.TestCase):
    def test_no_app_imports(self):
        """no module of core/mdb/ imports from apps/ or an app's top-level modules (config, app, v2, v3)"""
        paths = sorted(MDB_DIR.glob("*.py"))
        self.assertTrue(paths, MDB_DIR)
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names.add((node.module or "").split(".")[0])
            with self.subTest(module=path.name):
                self.assertFalse(names & APP_MODULES, names)

    def test_modules_import(self):
        """every module of core/mdb/ imports as core.mdb.<module> without app settings"""
        for path in sorted(MDB_DIR.glob("*.py")):
            name = "core.mdb" if path.stem == "__init__" else f"core.mdb.{path.stem}"
            with self.subTest(module=name):
                self.assertEqual(importlib.import_module(name).__name__, name)
