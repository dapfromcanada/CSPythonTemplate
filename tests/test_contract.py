"""Checks the shared contract and safety rules. Apps don't edit this file."""

import warnings
from pathlib import Path

import pytest

from base import report, storage
from base.answer import STATUSES
from base.command import all_commands, is_new_verb, name_problems, run

ANSWER_KEYS = {"ok", "status", "summary", "results", "messages", "app", "inputs", "command", "generated_at"}


def test_app_command_names_follow_the_rules():
    for name, cmd in all_commands().items():
        if cmd.base:
            continue
        assert not name_problems(name), name_problems(name)
        if is_new_verb(name):
            warnings.warn(f"'{name}' uses a new verb; it will be reviewed at release", stacklevel=2)


def test_every_option_uses_dashes():
    for cmd in all_commands().values():
        for opt in cmd.options:
            assert opt.name == opt.name.lower() and "_" not in opt.name, f"{cmd.name}: {opt.name}"


@pytest.mark.parametrize("name", ["version", "doctor", "commands", "config", "selftest"])
def test_base_commands_give_the_standard_answer(name):
    answer = run(name)
    assert ANSWER_KEYS <= set(answer)
    assert answer["status"] in STATUSES


def test_unknown_command_is_plain_error_not_crash():
    answer = run("check-nothing")
    assert answer["ok"] is False and answer["status"] == "fail"


def test_config_refuses_passwords():
    answer = run("config", set="db_password=hunter2")
    assert answer["ok"] is False
    assert "db_password" not in storage.load_settings()


def test_input_is_never_changed(demo_folder):
    before = {p: p.stat().st_mtime_ns for p in demo_folder.rglob("*")}
    run("check-demo", input_folder=str(demo_folder))
    after = {p: p.stat().st_mtime_ns for p in demo_folder.rglob("*")}
    assert before == after


def test_output_folder_sits_next_to_the_data(tmp_path):
    data = tmp_path / "20261028"
    data.mkdir()
    out = storage.output_dir_for(data)
    assert out == (tmp_path / f"_{storage.appinfo.NAME}").resolve()


def test_writing_outside_the_output_folder_is_refused(tmp_path):
    with pytest.raises(PermissionError):
        storage.ensure_inside(tmp_path / "elsewhere" / "x.txt", tmp_path / "out")


def test_report_csv_neutralises_formulas(tmp_path):
    import zipfile

    (tmp_path / "a.txt").write_text("same\nold\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text('same\n=HYPERLINK("http://x")\n', encoding="utf-8")
    run("compare-demo", file_a=str(tmp_path / "a.txt"), file_b=str(tmp_path / "b.txt"))
    out = tmp_path / "out"
    run("export-report", output_folder=str(out))
    with zipfile.ZipFile(next(out.glob("*.zip"))) as zf:
        csv_text = zf.read("problems.csv").decode()
    assert '=HYPERLINK' in csv_text and ",=HYPERLINK" not in csv_text and "'=HYPERLINK" in csv_text


def test_new_dated_folder_never_overwrites(tmp_path):
    first = storage.new_dated_folder(tmp_path, "Boresight")
    second = storage.new_dated_folder(tmp_path, "Boresight")
    assert first != second and first.is_dir() and second.is_dir()
    assert first.name.endswith("_Boresight")


def test_cli_exit_codes(capsys, demo_folder):
    from base.cli import main

    good = demo_folder / "sub2"
    good.mkdir()
    (good / "ok.txt").write_text("x")
    warn = demo_folder.parent / "warn_only"
    warn.mkdir()
    (warn / "warn.txt").write_text("x")
    assert main(["check-demo", "--input-folder", str(good)]) == 0
    assert main(["check-demo", "--input-folder", str(warn)]) == 1
    assert main(["check-demo", "--input-folder", str(demo_folder)]) == 2
    assert main(["check-demo", "--input-folder", str(demo_folder / "does-not-exist")]) == 3


def test_cli_survives_old_windows_console(tmp_path):
    """The Windows console can't show every character; the CLI must not crash on them."""
    import os
    import subprocess
    import sys

    (tmp_path / "a.txt").write_text("one\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("two\n", encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="cp1252", APPDATA=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    # The demo commands live in conftest.py, so the child process loads it before running the CLI.
    script = ("import sys; sys.path[:0] = ['tests', '.']; import conftest; from base.cli import main; "
              f"sys.exit(main(['compare-demo', '--file-a', r'{tmp_path / 'a.txt'}', "
              f"'--file-b', r'{tmp_path / 'b.txt'}']))")
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True,
    )
    assert result.returncode == 1, result.stderr.decode(errors="replace")
    assert b"Traceback" not in result.stderr


def test_selftest_command_passes(tmp_path):
    out = tmp_path / "selftest.txt"
    answer = run("selftest", output_file=str(out))
    assert answer["status"] == "pass", answer["summary"]
    assert "PASS" in out.read_text(encoding="utf-8")


def test_export_report_makes_a_whole_package(tmp_path, demo_folder):
    run("check-demo", input_folder=str(demo_folder))
    out = tmp_path / "out"
    answer = run("export-report", output_folder=str(out), all_rows=True)
    assert answer["ok"], answer["summary"]
    zips = list(out.glob("*.zip"))
    folders = [f for f in out.iterdir() if f.is_dir()]
    assert len(zips) == 1 and len(folders) == 1
    assert zips[0].stem == folders[0].name
    assert report.verify_package(zips[0]) == []
    assert report.verify_package(folders[0]) == []
    assert (folders[0] / "summary.html").is_file()


def test_zip_reports_bundles_every_report_and_keeps_the_folders(tmp_path, demo_folder):
    import time
    import zipfile

    run("check-demo", input_folder=str(demo_folder))
    out = tmp_path / "out"
    run("export-report", output_folder=str(out))
    time.sleep(1.1)  # report names carry the second
    run("export-report", output_folder=str(out))
    answer = run("zip-reports", results_folder=str(out))
    assert answer["ok"], answer["summary"]
    bundle = __import__("pathlib").Path(answer["results"][0]["message"])
    with zipfile.ZipFile(bundle) as zf:
        tops = {name.split("/")[0] for name in zf.namelist()}
    folders = {f.name for f in out.iterdir() if f.is_dir()}
    assert tops == folders and len(folders) == 2


def test_zip_reports_with_no_reports_is_a_plain_error(tmp_path):
    answer = run("zip-reports", results_folder=str(tmp_path))
    assert not answer["ok"] and "No reports found" in answer["summary"]
