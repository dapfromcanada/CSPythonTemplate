"""Test setup: keep tests away from the real settings and logs, and give the base tests
their own tiny demo commands.

Why demo commands: the base tests must keep working after an app replaces the example
commands (check-folder, compare-files). So the base tests never use app commands; they use
`check-demo` and `compare-demo` below, which exist only while the tests run.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from base.answer import error_answer, make_answer, worst_status  # noqa: E402
from base.command import Option, RunContext, all_commands, command  # noqa: E402


@pytest.fixture(autouse=True)
def private_appdata(tmp_path, monkeypatch):
    """Every test gets its own empty AppData, so real settings and logs are never touched."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "appdata"))
    yield


@pytest.fixture
def demo_rules(tmp_path, monkeypatch):
    """Point the base at a small test rules file instead of the app's own app/rules.yaml."""
    from base import rules

    path = tmp_path / "demo_rules.yaml"
    path.write_text(
        "version: 1\n"
        "check-demo:\n"
        "  empty_file: fail\n"
        "  large_file_mb: 500\n"
        "  ignore_names: [Thumbs.db]\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(rules, "BUILTIN_FILE", path)
    return path


@pytest.fixture
def demo_folder(tmp_path):
    """A small data folder: one good file, one 'warn' file, one empty file in a subfolder."""
    folder = tmp_path / "data"
    (folder / "sub").mkdir(parents=True)
    (folder / "good.txt").write_text("x")
    (folder / "warn_me.txt").write_text("x")
    (folder / "sub" / "empty.dat").write_text("")
    return folder


# ---------------------------------------------------------------- demo commands (tests only)

if "check-demo" not in all_commands():

    @command(
        "check-demo",
        "Test-only: empty file = fail, name containing 'warn' = warn, else pass.",
        options=[Option("input-folder", "Folder to check", kind="folder")],
    )
    def check_demo(input_folder: str, ctx: RunContext | None = None) -> dict:
        """Judge each file in a folder by a fixed, simple rule (used only by the base tests)."""
        ctx = ctx or RunContext()
        folder = Path(input_folder).resolve()
        if not folder.is_dir():
            return error_answer(f"Folder not found: {folder}", [str(folder)])
        files = sorted(p for p in folder.rglob("*") if p.is_file())
        rows = []
        for i, path in enumerate(files, start=1):
            relative = path.relative_to(folder).as_posix()
            if path.stat().st_size == 0:
                rows.append({"status": "fail", "item": relative, "message": "File is empty"})
            elif "warn" in path.name:
                rows.append({"status": "warn", "item": relative, "message": "Name says warn"})
            else:
                rows.append({"status": "pass", "item": relative, "message": "OK"})
            ctx.progress(i, len(files), relative)
        if not rows:
            return make_answer("warn", "No files.", rows, inputs=[str(folder)])
        return make_answer(worst_status(r["status"] for r in rows), f"{len(rows)} files.", rows,
                           inputs=[str(folder)])

    @command(
        "compare-demo",
        "Test-only: compare two text files line by line.",
        options=[Option("file-a", "First file", kind="file"), Option("file-b", "Second file", kind="file")],
    )
    def compare_demo(file_a: str, file_b: str) -> dict:
        """List differing lines as warnings (used only by the base tests)."""
        a, b = Path(file_a), Path(file_b)
        lines_a = a.read_text(encoding="utf-8").splitlines()
        lines_b = b.read_text(encoding="utf-8").splitlines()
        rows = [
            {"status": "warn", "item": f"line {n + 1}", "message": f"{x} → {y}", "value_b": y}
            for n, (x, y) in enumerate(zip(lines_a, lines_b, strict=False)) if x != y
        ]
        status = "warn" if rows else "pass"
        return make_answer(status, f"{len(rows)} line(s) differ.", rows, inputs=[str(a), str(b)])
