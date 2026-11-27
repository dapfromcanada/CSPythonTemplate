"""Safe readers, rules files, settings import/export, Excel reports, logging and progress."""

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


# ---------------------------------------------------------------- rules and settings

def test_answers_say_which_rules_were_used(demo_folder):
    answer = run("check-demo", input_folder=str(demo_folder))
    assert answer["rules"].startswith("built-in (")


def test_export_then_import_roundtrip(tmp_path, demo_rules):
    path = rules.export_settings(tmp_path / "settings.yaml")
    plan = rules.plan_import(path)
    assert plan.changes == [] and plan.loosened == []


def test_import_warns_when_a_check_gets_less_strict(tmp_path, demo_rules):
    import yaml

    data = yaml.safe_load(rules.settings_yaml())
    data["rules"]["check-demo"]["empty_file"] = "warn"  # fail -> warn: less strict
    data["rules"]["check-demo"]["large_file_mb"] = 900
    path = tmp_path / "van42.yaml"
    path.write_text(yaml.safe_dump(data))
    plan = rules.plan_import(path)
    assert {c.path for c in plan.changes} == {"check-demo.empty_file", "check-demo.large_file_mb"}
    assert [c.path for c in plan.loosened] == ["check-demo.empty_file"]
    rules.apply_import(plan)
    assert rules.describe().startswith("imported from van42.yaml")
    rules.reset_to_builtin()
    assert rules.describe().startswith("built-in")


@pytest.mark.parametrize("bad", [
    {"check-demo": {"empty_file": "fail"}},  # missing settings
    {"version": 1, "check-demo": {"empty_file": "maybe", "large_file_mb": 500,
                                  "ignore_names": []}},  # unknown status
    {"version": 1, "surprise": 1, "check-demo": {}},  # unknown setting
])
def test_broken_rules_are_refused(tmp_path, bad, demo_rules):
    import yaml

    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump({"app": rules.appinfo.NAME, "rules": bad}))
    with pytest.raises(rules.RulesError):
        rules.plan_import(path)


def test_settings_for_another_app_are_refused(tmp_path):
    path = tmp_path / "other.yaml"
    path.write_text("app: SomethingElse\nrules: {}\n")
    with pytest.raises(rules.RulesError, match="SomethingElse"):
        rules.plan_import(path)


# ---------------------------------------------------------------- Excel report

def test_excel_keeps_session_ids_and_never_makes_formulas(tmp_path, demo_folder):
    answer = run("check-demo", input_folder=str(demo_folder))
    answer["results"].append({"status": "warn", "item": "20261028.090619", "message": '=HYPERLINK("x")'})
    zip_path = report.export_package(answer, tmp_path / "out", all_rows=True)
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
    assert info["rules"].startswith("built-in")


def test_loosening_inside_a_list_of_named_rules_is_caught():
    old = {"s": {"rules": [{"name": "enabled", "match": "*/Enabled", "severity": "red"},
                           {"name": "units", "match": "*Units", "severity": "red"}]}}
    new = {"s": {"rules": [{"name": "enabled", "match": "*/Enabled", "severity": "ignore"}]}}
    changes = {c.path: c for c in rules.differences(old, new)}
    assert changes["s.rules.enabled.severity"].loosens
    assert changes["s.rules.units"].loosens  # removed rule = that check no longer happens
