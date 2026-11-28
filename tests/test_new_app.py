"""base.new_app: a fresh template copy becomes an empty app in one step, safely."""

import shutil
import subprocess
from pathlib import Path

import pytest

from base import new_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def copy(tmp_path):
    """A copy of the parts of the template new_app changes."""
    dest = tmp_path / "fresh"
    for rel in ("app", "samples"):
        shutil.copytree(ROOT / rel, dest / rel, ignore=shutil.ignore_patterns("__pycache__"))
    for rel in ("pyproject.toml", "SPEC.md", "README.md"):
        shutil.copy(ROOT / rel, dest / rel)
    if new_app.current_name(dest) != new_app.TEMPLATE_NAME:
        pytest.skip("this is an app, not the template")
    return dest


def _run(copy, name="DriveCheck"):
    return new_app.main(["--name", name, "--title", "Drive Check", "--initials", "DC",
                         "--root", str(copy), "--no-icon"])


def test_new_app_cleans_out_examples_and_renames(copy):
    assert _run(copy) == 0
    assert new_app.current_name(copy) == "DriveCheck"
    info = (copy / "app" / "app_info.py").read_text(encoding="utf-8")
    assert 'DISPLAY_NAME = "Drive Check"' in info and 'MAIN_COMMAND = ""' in info
    assert not (copy / "app" / "commands" / "check_folder.py").exists()
    assert not (copy / "samples" / "check-folder").exists()
    assert (copy / "app" / "rules.yaml").read_text(encoding="utf-8").strip().endswith("version: 1")
    assert 'name = "drivecheck"' in (copy / "pyproject.toml").read_text(encoding="utf-8")
    assert (copy / "SPEC.md").read_text(encoding="utf-8").startswith("# SPEC — Drive Check")


def test_new_app_refuses_to_run_twice(copy):
    assert _run(copy) == 0
    assert _run(copy, "Other") == 3


def test_name_used_by_another_app_is_refused(copy):
    (new_app.settings_root() / "ProjectCompare").mkdir(parents=True)
    assert _run(copy, "projectcompare") == 3
    assert (copy / "app" / "commands" / "check_folder.py").exists(), "nothing changed when refused"


@pytest.mark.parametrize("bad", ["ab", "Drive Check", "1Drive", "CSPythonTemplate"])
def test_bad_names_are_refused(bad):
    with pytest.raises(new_app.NewAppProblem):
        new_app.check_name(bad)


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_template_link_becomes_fetch_only(tmp_path):
    tpl = tmp_path / "CSPythonTemplate"
    tpl.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tpl, check=True)
    app = tmp_path / "app"
    subprocess.run(["git", "clone", "-q", str(tpl), str(app)], check=True, capture_output=True)
    new_app.make_template_fetch_only(app)
    remotes = subprocess.run(["git", "remote", "-v"], cwd=app, capture_output=True, text=True).stdout
    assert "origin" not in remotes
    assert f"template\t{new_app.NO_PUSH_URL} (push)" in remotes
