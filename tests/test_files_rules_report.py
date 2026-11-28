"""Safe readers, the rules file, Excel reports, logging and progress."""

import json
import logging
import zipfile

import pytest

from base import files, logs, report, rules, storage, support
from base.command import RunContext, run

# ---------------------------------------------------------------- safe readers

def test_xml_with_doctype_is_refused(tmp_path):
    bomb = tmp_path / "bomb.xml"
    bomb.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
    with pytest.raises(files.FileProblem, match="DOCTYPE"):
        files.read_xml(bomb)


def test_normal_xml_reads(tmp_path):
    good = tmp_path / "settings.xml"
    good.write_text("<settings><camera exposure='12'/></settings>")
    assert files.read_xml(good).find("camera").get("exposure") == "12"


def test_broken_json_is_a_plain_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(files.FileProblem, match="bad.json is not valid JSON"):
        files.read_json(bad)


def test_size_limit(tmp_path):
    big = tmp_path / "big.txt"
    big.write_text("x" * 2_000_000)
    with pytest.raises(files.FileProblem, match="MB"):
        files.read_text(big, max_mb=1)


def test_csv_and_ini(tmp_path):
    (tmp_path / "a.csv").write_text("session,value\n20261028.090619,1\n")
    assert files.read_csv(tmp_path / "a.csv")[0]["session"] == "20261028.090619"
    (tmp_path / "a.ini").write_text("[cam]\npath=%(home)s/x\n")
    assert files.read_ini(tmp_path / "a.ini")["cam"]["path"] == "%(home)s/x"  # no expansion


def test_checkpoint_resumes(tmp_path):
    db = tmp_path / "progress.sqlite"
    with files.Checkpoint(db) as cp:
        cp.done("img1", "pass")
        cp.done("img2", "fail")
    with files.Checkpoint(db) as cp:  # e.g. after a crash
        assert cp.is_done("img1") and cp.is_done("img2") and not cp.is_done("img3")
        assert cp.count() == 2 and cp.results()["img2"] == "fail"


# ---------------------------------------------------------------- rules

def test_answers_say_which_rules_were_used(demo_folder, demo_rules):
    answer = run("check-demo", input_folder=str(demo_folder))
    assert answer["rules"] == f"app/rules.yaml ({rules.fingerprint(rules.builtin())})"


def test_broken_rules_file_is_a_plain_error(demo_rules):
    demo_rules.write_text("check-demo: [unclosed\n", encoding="utf-8")
    with pytest.raises(rules.RulesError, match="not valid YAML"):
        rules.get("check-demo")


def test_missing_rules_section_is_a_plain_error(demo_rules):
    with pytest.raises(rules.RulesError, match="no 'nothing-here' section"):
        rules.get("nothing-here")


# ---------------------------------------------------------------- Excel report

def test_excel_keeps_session_ids_and_never_makes_formulas(tmp_path, demo_folder):
    answer = run("check-demo", input_folder=str(demo_folder))
    answer["results"].append({"status": "warn", "item": "20261028.090619", "message": '=HYPERLINK("x")'})
    _folder, zip_path = report.export_package(answer, tmp_path / "out", all_rows=True)
    assert report.verify_package(zip_path) == []
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        sheet = zipfile.ZipFile(__import__("io").BytesIO(zf.read("problems.xlsx"))).read("xl/worksheets/sheet1.xml")
    assert {"problems.xlsx", "problems.csv", "all_rows.xlsx", "summary.html", "info.json"} <= names
    assert b"<f>" not in sheet, "a cell became a formula"
    from openpyxl import load_workbook

    with zipfile.ZipFile(zip_path) as zf:
        wb = load_workbook(__import__("io").BytesIO(zf.read("problems.xlsx")))
    values = [c.value for row in wb.active.iter_rows() for c in row]
    assert "20261028.090619" in values and '=HYPERLINK("x")' in values


# ---------------------------------------------------------------- logging, errors, progress

def test_every_command_run_is_logged(caplog, demo_folder):
    with caplog.at_level(logging.INFO):
        run("check-demo", input_folder=str(demo_folder))
    text = caplog.text
    assert "start check-demo" in text and "finished check-demo: fail" in text


def test_error_details_have_what_a_ticket_needs():
    text = support.error_details("Disk full", "Traceback ...", command="export-report")
    for part in ("App:", "Time:", "Command: export-report", "Log:", "Error: Disk full", "Traceback"):
        assert part in text


def test_help_package_has_logs_and_settings(tmp_path):
    logs.setup_logging()
    logging.getLogger("test").info("hello")
    package = support.make_help_package(tmp_path)
    with zipfile.ZipFile(package) as zf:
        names = zf.namelist()
    assert "settings.yaml" in names and "about.txt" in names


def test_progress_is_throttled_but_always_reports_the_end():
    seen = []
    ctx = RunContext(on_progress=lambda d, t, i: seen.append(d))
    for i in range(1, 10_001):
        ctx.progress(i, 10_000, f"img{i}")
    assert seen[-1] == 10_000 and len(seen) < 100


def test_detailed_logging_setting_defaults_to_prototype():
    assert logs.detailed() == storage.appinfo.PROTOTYPE
    logs.set_detailed(False)
    assert logs.detailed() is False


def test_info_json_names_the_rules(tmp_path, demo_folder):
    run("check-demo", input_folder=str(demo_folder))
    out = tmp_path / "out"
    run("export-report", output_folder=str(out))
    with zipfile.ZipFile(next(out.glob("*.zip"))) as zf:
        info = json.loads(zf.read("info.json"))
    assert info["rules"].startswith("app/rules.yaml (")


# ---------------------------------------------------------------- settings in the report

def _settings_command():
    from base.answer import make_answer
    from base.command import Option, all_commands, command

    if "check-settings-demo" not in all_commands():
        @command(
            "check-settings-demo",
            "Test-only: a check with a run choice.",
            options=[
                Option("input-folder", "Folder", kind="folder"),
                Option("tolerance-mm", "Allowed difference", kind="number", required=False, default=2.5),
                Option("strict", "Strict mode", kind="flag", required=False, default=False),
            ],
        )
        def check_settings_demo(input_folder: str, tolerance_mm: float = 2.5, strict: bool = False) -> dict:
            """Always passes; only here so the settings snapshot can be tested."""
            return make_answer("pass", "ok", [{"status": "pass", "item": "x", "message": "ok"}],
                               inputs=[input_folder])


def test_answer_records_the_rules_and_choices_used(demo_rules, demo_folder):
    run("check-demo", input_folder=str(demo_folder))
    answer = run("check-demo", input_folder=str(demo_folder))
    assert answer["settings"]["rules"] == {
        "check-demo": {"empty_file": "fail", "large_file_mb": 500, "ignore_names": ["Thumbs.db"]}
    }
    _settings_command()
    answer = run("check-settings-demo", input_folder=str(demo_folder), strict=True)
    assert answer["settings"]["choices"] == {"tolerance-mm": 2.5, "strict": True}


def test_report_shows_the_settings_from_the_run_not_from_now(demo_rules, demo_folder, tmp_path):
    answer = run("check-demo", input_folder=str(demo_folder))
    demo_rules.write_text("check-demo:\n  large_file_mb: 9999\n", encoding="utf-8")  # edited after the run
    folder, _zip = report.export_package(answer, tmp_path / "out")
    page = (folder / "summary.html").read_text(encoding="utf-8")
    assert "Settings used" in page and "large_file_mb" in page and ">500<" in page
    assert "9999" not in page
    info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    assert info["settings"]["rules"]["check-demo"]["large_file_mb"] == 500
    from openpyxl import load_workbook

    wb = load_workbook(folder / "problems.xlsx")
    assert "Settings used" in wb.sheetnames
    values = [c.value for row in wb["Settings used"].iter_rows() for c in row]
    assert "check-demo › large_file_mb" in values and "500" in values


def test_a_list_of_rules_gives_one_readable_row_each():
    answer = {"settings": {"rules": {"compare": {"tolerance": 0.5, "rules": [
        {"name": "timestamps", "match": "**/TimeChanged", "severity": "ignore"},
        {"match": "**/Units", "severity": "red"},
    ]}}}}
    rows = report.settings_rows(answer)
    assert ("Rule", "compare › tolerance", 0.5) in rows
    assert ("Rule", "compare › rules › timestamps", "match: **/TimeChanged · severity: ignore") in rows
    assert ("Rule", "compare › rules › 2", "match: **/Units · severity: red") in rows
