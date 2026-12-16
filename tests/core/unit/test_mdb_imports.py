"""The shared packages core/mdb/ (PLAN_tsp-tabs T1) and core/tabpage/ (T2) stand on their own: no
module imports from an app (apps/, or an app's top-level modules app, config, tabpage, v1, v2), and every
module imports without app settings."""
import ast
import importlib
import unittest

import support

CORE_DIR = support.CORE_PARENT_DIR / "core"
MDB_DIR = CORE_DIR / "mdb"
TABPAGE_DIR = CORE_DIR / "tabpage"
APP_MODULES = {"apps", "app", "config", "tabpage", "v1", "v2"}


def module_name(path) -> str:
    parts = list(path.relative_to(support.CORE_PARENT_DIR).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def imported_tops(path) -> set:
    """The top-level names of the absolute imports of a module (relative imports: level > 0)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add((node.module or "").split(".")[0])
    return names


class ImportsTest(unittest.TestCase):
    def test_no_app_imports(self):
        """no module of core/mdb/ imports from apps/ or an app's top-level modules (app, config, tabpage, v1, v2)"""
        paths = sorted(MDB_DIR.glob("*.py"))
        self.assertTrue(paths, MDB_DIR)
        for path in paths:
            with self.subTest(module=path.name):
                names = imported_tops(path)
                self.assertFalse(names & APP_MODULES, names)

    def test_modules_import(self):
        """every module of core/mdb/ imports as core.mdb.<module> without app settings"""
        for path in sorted(MDB_DIR.glob("*.py")):
            name = module_name(path)
            with self.subTest(module=name):
                self.assertEqual(importlib.import_module(name).__name__, name)

    def test_tabpage_no_app_imports(self):
        """no module of core/tabpage/ (with cards/ and plots/) imports from apps/ or an app's top-level modules (app, config, tabpage, v1, v2), even inside a function"""
        paths = sorted(TABPAGE_DIR.rglob("*.py"))
        self.assertIn(TABPAGE_DIR / "cards" / "download.py", paths)
        self.assertIn(TABPAGE_DIR / "plots" / "trumpet.py", paths)
        for path in paths:
            with self.subTest(module=str(path.relative_to(TABPAGE_DIR))):
                names = imported_tops(path)
                self.assertFalse(names & APP_MODULES, names)

    def test_tabpage_modules_import(self):
        """every module of core/tabpage/ imports as core.tabpage.<module> without app settings"""
        for path in sorted(TABPAGE_DIR.rglob("*.py")):
            name = module_name(path)
            with self.subTest(module=name):
                self.assertEqual(importlib.import_module(name).__name__, name)
