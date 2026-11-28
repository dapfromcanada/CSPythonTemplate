"""The base update path: a newer template base arrives, app files stay untouched, no push."""

import shutil
import subprocess
from pathlib import Path

import pytest

from base import updater

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                   check=True, capture_output=True)


def _template(tmp_path) -> Path:
    tpl = tmp_path / "template"
    (tpl / "base").mkdir(parents=True)
    (tpl / "app").mkdir()
    (tpl / "base" / "__init__.py").write_text('BASE_VERSION = "1.0.0"\n')
    (tpl / "base" / "old.py").write_text("x = 1\n")
    (tpl / "app" / "app_info.py").write_text('NAME = "CSPythonTemplate"\n')
    (tpl / "pyproject.toml").write_text('[project]\nname = "t"\ndependencies = ["PyYAML>=6"]\n')
    (tpl / ".gitignore").write_text(".venv/\n")
    _git(tpl, "init", "-q", "-b", "main")
    _git(tpl, "add", "-A")
    _git(tpl, "commit", "-q", "-m", "v1")
    return tpl


def _new_app(tmp_path, tpl) -> Path:
    app = tmp_path / "myapp"
    _git(tmp_path, "clone", "-q", str(tpl), str(app))
    # First-run step 0: keep the template as a fetch-only link.
    _git(app, "remote", "rename", "origin", "template")
    _git(app, "remote", "set-url", "--push", "template", updater.NO_PUSH_URL)
    (app / "app" / "app_info.py").write_text('NAME = "MyApp"\n')
    _git(app, "commit", "-q", "-am", "my app")
    return app


def test_update_brings_new_base_and_keeps_app_files(tmp_path):
    tpl = _template(tmp_path)
    app = _new_app(tmp_path, tpl)
    (tpl / "base" / "__init__.py").write_text('BASE_VERSION = "1.1.0"\n')
    (tpl / "base" / "new.py").write_text("y = 2\n")
    (tpl / "pyproject.toml").write_text('[project]\nname = "t"\ndependencies = ["PyYAML>=6", "openpyxl>=3"]\n')
    (tpl / ".gitignore").write_text(".venv/\nreal_samples/\n")
    _git(tpl, "add", "-A")
    _git(tpl, "commit", "-q", "-m", "v1.1")

    plan = updater.plan(app)
    assert (plan.current, plan.latest) == ("1.0.0", "1.1.0")
    assert ("A", "base/new.py") in plan.changed and ("M", "base/__init__.py") in plan.changed
    assert plan.new_packages == ["openpyxl"]
    assert plan.new_ignore_lines == ["real_samples/"]
    assert not (app / "base" / "new.py").exists(), "plan alone must not change anything"

    updater.apply(app)
    assert (app / "base" / "new.py").exists()
    assert 'NAME = "MyApp"' in (app / "app" / "app_info.py").read_text(), "app files must stay"


def test_update_refuses_when_base_has_unsaved_edits(tmp_path):
    app = _new_app(tmp_path, _template(tmp_path))
    (app / "base" / "old.py").write_text("x = 99  # local edit\n")
    with pytest.raises(updater.UpdateProblem, match="unsaved changes"):
        updater.apply(app)


def test_the_template_link_cannot_be_pushed_to(tmp_path):
    app = _new_app(tmp_path, _template(tmp_path))
    done = subprocess.run(["git", "push", "template", "main"], cwd=app, capture_output=True, text=True)
    assert done.returncode != 0


def test_no_template_link_is_explained(tmp_path):
    app = _new_app(tmp_path, _template(tmp_path))
    _git(app, "remote", "remove", "template")
    with pytest.raises(updater.UpdateProblem, match="no \"template\" link"):
        updater.plan(app)


def test_bootstrap_file_that_matches_the_template_does_not_block(tmp_path):
    """Old apps copy in updater.py first; that alone must not count as a local edit."""
    tpl = _template(tmp_path)
    app = _new_app(tmp_path, tpl)
    (tpl / "base" / "updater_like.py").write_text("z = 3\n")
    (tpl / "base" / "__init__.py").write_text('BASE_VERSION = "1.1.0"\n')
    _git(tpl, "add", "-A")
    _git(tpl, "commit", "-q", "-m", "v1.1")
    _git(app, "fetch", "-q", "template")
    _git(app, "checkout", "template/main", "--", "base/updater_like.py")  # the bootstrap step
    result = updater.apply(app)
    assert result.current == "1.0.0" and (app / "base" / "__init__.py").read_text().count("1.1.0")
