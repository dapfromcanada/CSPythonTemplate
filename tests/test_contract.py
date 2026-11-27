"""Checks the shared contract and safety rules. Apps don't edit this file."""

import warnings
from pathlib import Path

import pytest

from base import report, storage
from base.answer import STATUSES
from base.command import all_commands, is_new_verb, name_problems, run

ANSWER_KEYS = {"ok", "status", "summary", "results", "messages", "app", "inputs", "command", "generated_at"}
SAMPLE_INPUT = Path(__file__).resolve().parents[1] / "samples" / "check-folder" / "basic" / "input"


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


def test_input_is_never_changed():
    before = {p: p.stat().st_mtime_ns for p in SAMPLE_INPUT.rglob("*")}
    run("check-folder", input_folder=str(SAMPLE_INPUT))
    after = {p: p.stat().st_mtime_ns for p in SAMPLE_INPUT.rglob("*")}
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

    folder = Path(__file__).resolve().parents[1] / "samples" / "compare-files" / "different"
    run("compare-files", file_a=str(folder / "a.txt"), file_b=str(folder / "b.txt"))
    run("export-report", output_folder=str(tmp_path))
    with zipfile.ZipFile(next(tmp_path.glob("*.zip"))) as zf:
        csv_text = zf.read("problems.csv").decode()
    assert '=HYPERLINK' in csv_text and ",=HYPERLINK" not in csv_text and "'=HYPERLINK" in csv_text


def test_new_dated_folder_never_overwrites(tmp_path):
    first = storage.new_dated_folder(tmp_path, "Boresight")
    second = storage.new_dated_folder(tmp_path, "Boresight")
    assert first != second and first.is_dir() and second.is_dir()
    assert first.name.endswith("_Boresight")


def test_cli_exit_codes(capsys):
    from base.cli import main

    folder = Path(__file__).resolve().parents[1] / "samples"
    assert main(["check-folder", "--input-folder", str(folder / "check-folder" / "all-good" / "input")]) == 0
    assert main(["compare-files", "--file-a", str(folder / "compare-files" / "different" / "a.txt"),
                 "--file-b", str(folder / "compare-files" / "different" / "b.txt")]) == 1
    assert main(["check-folder", "--input-folder", str(folder / "check-folder" / "basic" / "input")]) == 2
    assert main(["check-folder", "--input-folder", str(folder / "does-not-exist")]) == 3


def test_cli_survives_old_windows_console(tmp_path):
    """The Windows console can't show every character; the CLI must not crash on them."""
    import os
    import subprocess
    import sys

    folder = Path(__file__).resolve().parents[1] / "samples" / "compare-files" / "different"
    env = dict(os.environ, PYTHONIOENCODING="cp1252", APPDATA=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path))
    result = subprocess.run(
        [sys.executable, "-m", "base", "compare-files", "--file-a", str(folder / "a.txt"),
         "--file-b", str(folder / "b.txt")],
        cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True,
    )
    assert result.returncode == 1, result.stderr.decode(errors="replace")
    assert b"Traceback" not in result.stderr


def test_selftest_command_passes(tmp_path):
    out = tmp_path / "selftest.txt"
    answer = run("selftest", output_file=str(out))
    assert answer["status"] == "pass", answer["summary"]
    assert "PASS" in out.read_text(encoding="utf-8")


def test_export_report_makes_a_whole_package(tmp_path):
    run("check-folder", input_folder=str(SAMPLE_INPUT))
    answer = run("export-report", output_folder=str(tmp_path), all_rows=True)
    assert answer["ok"], answer["summary"]
    zips = list(tmp_path.glob("*.zip"))
    assert len(zips) == 1
    assert report.verify_package(zips[0]) == []
