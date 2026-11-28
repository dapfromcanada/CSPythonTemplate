"""The read-only system scan: matching known software, the living list, the report."""

from base import system_scan
from base.command import run

FACTS = {
    "computer": "VAN42",
    "os": {"name": "Windows 11 Pro", "version": "10.0.26100"},
    "cpu": {"name": "Intel i7", "cores": 8},
    "memory_gb": 32,
    "gpus": [{"name": "NVIDIA RTX A2000", "driver": "560.94"}],
    "cuda": "12.6",
    "drives": [{"drive": "E:", "label": "DATA", "size_gb": 3725.0, "free_gb": 1200.5}],
    "programs": [{"name": "Arena SDK (x64)", "version": "1.0.47"}, {"name": "Notepad++"}],
    "services": [{"name": "ACS_VideoQC", "display": "ACS VideoQC Service", "status": "Running"}],
    "devices": [{"name": "Magewell Pro Capture Dual HDMI", "kind": "Media"}],
}


def test_living_list_in_manuals_folder_adds_to_builtin(tmp_path):
    (tmp_path / "known_software.yaml").write_text(
        "software:\n"
        "  - {name: LUCID Arena SDK, look_for: [arena sdk, ArenaView], manual: vendor-html/TDR054S}\n"
        "  - {name: broken entry}\n", encoding="utf-8")
    names = {k["name"] for k in system_scan.load_known(tmp_path)}
    assert "LUCID Arena SDK" in names and "Microsoft SQL Server" in names
    assert "broken entry" not in names, "entries without look_for are skipped"


def test_match_finds_programs_services_and_devices_any_case():
    known = [{"name": "LUCID Arena SDK", "look_for": ["arena sdk"], "manual": "vendor-html/TDR054S"},
             {"name": "ACS", "look_for": ["ACS VideoQC"]},
             {"name": "Magewell capture", "look_for": ["magewell"]},
             {"name": "Gocator GoSDK", "look_for": ["GoSDK"]}]
    found = {f.name: f for f in system_scan.match(known, FACTS)}
    assert found["LUCID Arena SDK"].where == "program" and "1.0.47" in found["LUCID Arena SDK"].detail
    assert found["ACS"].where == "service" and found["Magewell capture"].where == "device"
    assert "Gocator GoSDK" not in found


def test_report_has_the_facts_and_points_to_manuals():
    known = [{"name": "LUCID Arena SDK", "look_for": ["arena sdk"], "manual": "vendor-html/TDR054S"},
             {"name": "Gocator GoSDK", "look_for": ["GoSDK"]}]
    text = system_scan.render(FACTS, system_scan.match(known, FACTS), known)
    for wanted in ("VAN42", "Windows 11 Pro", "RTX A2000", "CUDA: 12.6", "E: (DATA)",
                   "LUCID Arena SDK", "manual: vendor-html/TDR054S", "not found here", "Gocator GoSDK"):
        assert wanted in text, wanted
    assert "never commit" in text


def test_show_system_command_runs_and_remembers_the_manuals_folder(tmp_path):
    from base import storage

    answer = run("show-system", manuals_folder=str(tmp_path))
    assert answer["ok"], answer["summary"]
    assert storage.get_setting("manuals_folder") == str(tmp_path)


def test_one_line_per_known_item_even_when_seen_many_times():
    facts = {"programs": [{"name": f"Microsoft SQL Server part {i}"} for i in range(6)]}
    known = [{"name": "Microsoft SQL Server", "look_for": ["Microsoft SQL Server"]}]
    text = system_scan.render(facts, system_scan.match(known, facts), known)
    assert text.count("**Microsoft SQL Server**") == 1 and "+3 more" in text
