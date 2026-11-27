"""Guards the template's structure, so every app stays built the same way."""

import ast
import re
import tomllib
from pathlib import Path

from base import appinfo

ROOT = Path(__file__).resolve().parents[1]
HEADLESS = [p for p in (ROOT / "base").rglob("*.py") if "gui" not in p.relative_to(ROOT / "base").parts]
HEADLESS += list((ROOT / "app" / "commands").rglob("*.py")) + list((ROOT / "app" / "core").rglob("*.py"))
GUI_FILES = list((ROOT / "base" / "gui").rglob("*.py")) + list((ROOT / "app" / "panels").rglob("*.py"))
WIDGET_BASES = {"QWidget", "QMainWindow", "QDialog", "QFrame"}
SETUP_HELPERS = ["_create_widgets", "_create_layouts", "_connect_signals", "_apply_styles", "_load_initial_state"]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_logic_never_imports_qt():
    """Commands and base logic run headless (CLI, tests, packaged self-test). Screens live in gui/ and panels/."""
    offenders = [str(p.relative_to(ROOT)) for p in HEADLESS
                 if any(n.startswith(("PySide6", "PyQt")) for n in _imports(p))]
    assert not offenders, f"Qt imported outside the GUI: {offenders}"


def test_widgets_follow_gui_coding_standards():
    """GUI_Coding_Standards.md section 1: __init__ only calls the five setup helpers, in order."""
    problems = []
    for path in GUI_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            bases = {getattr(b, "id", getattr(b, "attr", "")) for b in cls.bases}
            if not bases & WIDGET_BASES:
                continue
            init = next((f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == "__init__"), None)
            if init is None:
                continue
            params = {a.arg for a in init.args.args}
            calls = []
            for stmt in init.body:
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                    func = stmt.value.func
                    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Call):
                        continue  # super().__init__(...)
                    calls.append(getattr(func, "attr", "?"))
                elif (isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Name)
                      and stmt.value.id in params):
                    continue  # self.x = constructor argument
                else:
                    problems.append(f"{path.name}:{cls.name}: __init__ line {stmt.lineno} is not a setup call")
            if calls != SETUP_HELPERS:
                problems.append(f"{path.name}:{cls.name}: __init__ calls {calls}, expected {SETUP_HELPERS}")
    assert not problems, "\n".join(problems)


def test_one_version_number():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == appinfo.VERSION, "pyproject.toml and app/app_info.py VERSION differ"


def test_changelog_mentions_current_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## {re.escape(appinfo.VERSION)}\b", changelog, re.M), \
        f"CHANGELOG.md has no '## {appinfo.VERSION}' entry"


def test_code_style_ruff():
    """Same style in every app. Skipped if ruff is not installed."""
    import shutil
    import subprocess
    import sys

    import pytest

    try:
        import ruff  # noqa: F401
    except ImportError:
        if not shutil.which("ruff"):
            pytest.skip("ruff not installed")
    result = subprocess.run([sys.executable, "-m", "ruff", "check", str(ROOT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_files_stay_small():
    """Modular rule: split a file into app/core modules once it grows past about this size."""
    import warnings

    for path in list((ROOT / "app").rglob("*.py")):
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > 400:
            warnings.warn(f"{path.relative_to(ROOT)} has {lines} lines: time to split it into app/core modules",
                          stacklevel=2)
