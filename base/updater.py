r"""Bring a newer base from the template into an app ("Update to the latest base").

    .venv\Scripts\python -m base update [--apply]     (normal)
    .venv\Scripts\python -m base.updater [--apply]    (also works in apps older than base 1.3.0)

How it works: every app keeps a fetch-only Git link called "template" to the template
repo (CLAUDE.md first-run step 0). This module fetches it, lists the BASE-OWNED files that
changed, and (with apply=True) copies them in from the template. It never touches
app-owned files (app/, samples/, SPEC.md, pyproject.toml ...), never commits and never
pushes: Claude runs the tests and the user says "save my work".

Safety: it refuses when base-owned files have uncommitted edits (they would be lost), and
it reports new packages the template needs instead of editing pyproject.toml itself.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REMOTE = "template"
BRANCH = "main"
NO_PUSH_URL = "NO_PUSH_this_is_the_template"  # push URL that can never work

# Files the base owns. Everything else belongs to the app and is never overwritten.
BASE_OWNED = [
    "base",
    "resources",
    "tests/conftest.py",
    "tests/test_architecture.py",
    "tests/test_contract.py",
    "tests/test_files_rules_report.py",
    "tests/test_gui_smoke.py",
    "tests/test_samples.py",
    "tests/test_updater.py",
    "tests/test_new_app.py",
    "CLAUDE.md",
    "GUI_Coding_Standards.md",
    "RELEASE.md",
    "launch.bat",
    "build.bat",
    "run_app.py",
    ".claude/settings.json",
    "vendor/wheels/README.md",
]


class UpdateProblem(Exception):
    """Something stops the update; the message is plain words for the user."""


@dataclass
class UpdatePlan:
    """What an update would do (or did)."""

    current: str
    latest: str
    changed: list[tuple[str, str]] = field(default_factory=list)  # (A/M/D, path)
    new_packages: list[str] = field(default_factory=list)
    new_ignore_lines: list[str] = field(default_factory=list)  # .gitignore is app-owned: report only


def _git(root: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=120)
    except FileNotFoundError as exc:
        raise UpdateProblem("Git is not installed on this computer.") from exc
    if done.returncode != 0:
        raise UpdateProblem(f"git {' '.join(args[:2])} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout


def _version(init_text: str) -> str:
    match = re.search(r'BASE_VERSION\s*=\s*"([^"]+)"', init_text)
    return match.group(1) if match else "unknown"


def _package_names(pyproject_text: str) -> set[str]:
    deps = tomllib.loads(pyproject_text).get("project", {}).get("dependencies", [])
    return {re.split(r"[<>=!~;\[ ]", d, maxsplit=1)[0].strip().lower() for d in deps}


def link_template(root: Path, url: str) -> None:
    """Add the fetch-only "template" link (for apps made before base 1.3.0)."""
    remotes = _git(root, "remote").split()
    if REMOTE not in remotes:
        _git(root, "remote", "add", REMOTE, url)
    _git(root, "remote", "set-url", "--push", REMOTE, NO_PUSH_URL)


def plan(root: Path) -> UpdatePlan:
    """Fetch the template and work out which base-owned files would change."""
    root = Path(root)
    if REMOTE not in _git(root, "remote").split():
        raise UpdateProblem('This app has no "template" link. Ask Claude to add it '
                            "(see CLAUDE.md, \"Update to the latest base\").")
    _git(root, "fetch", "--quiet", REMOTE)
    target = f"{REMOTE}/{BRANCH}"
    current = _version((root / "base" / "__init__.py").read_text(encoding="utf-8"))
    latest = _version(_git(root, "show", f"{target}:base/__init__.py"))
    result = UpdatePlan(current, latest)
    diff = _git(root, "diff", "--name-status", "--no-renames", "HEAD", target, "--", *BASE_OWNED)
    for line in diff.splitlines():
        status, _, path = line.partition("\t")
        # Files only the app has (status D: in HEAD, not in template) are app additions under a
        # base folder name, e.g. resources/<team>/notes.md: keep them.
        if status in {"A", "M"}:
            result.changed.append((status, path))
    app_packages = _package_names((root / "pyproject.toml").read_text(encoding="utf-8"))
    template_packages = _package_names(_git(root, "show", f"{target}:pyproject.toml"))
    result.new_packages = sorted(template_packages - app_packages)
    ignore = root / ".gitignore"
    have = set(ignore.read_text(encoding="utf-8").splitlines()) if ignore.exists() else set()
    result.new_ignore_lines = [line for line in _git(root, "show", f"{target}:.gitignore").splitlines()
                               if line.strip() and not line.startswith("#") and line not in have]
    return result


def apply(root: Path) -> UpdatePlan:
    """Copy the changed base-owned files in from the template. Does not commit."""
    root = Path(root)
    if REMOTE in _git(root, "remote").split():
        _git(root, "fetch", "--quiet", REMOTE)
    lines = _git(root, "status", "--porcelain", "--", *BASE_OWNED).splitlines()
    # A changed file that already matches the template loses nothing (e.g. updater.py itself
    # after the first-time bootstrap), so only real local edits stop the update.
    dirty = "\n".join(
        line for line in lines
        if subprocess.run(["git", "diff", "--quiet", f"{REMOTE}/{BRANCH}", "--", line[3:].strip('"')],
                          cwd=root).returncode != 0
    )
    if dirty:
        raise UpdateProblem("Some base files have unsaved changes, so updating would lose them. "
                            "Save or undo them first:\n" + dirty)
    result = plan(root)
    paths = [path for _, path in result.changed]
    if paths:
        _git(root, "checkout", f"{REMOTE}/{BRANCH}", "--", *paths)
    return result


def main(argv: list[str] | None = None) -> int:
    """Standalone use, so an app older than base 1.3.0 can bootstrap: print the plan or apply it."""
    import argparse

    parser = argparse.ArgumentParser(description="Bring in the newest base from the template.")
    parser.add_argument("--apply", action="store_true", help="copy the new base files in")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        result = apply(root) if args.apply else plan(root)
    except UpdateProblem as exc:
        print(f"NOT DONE: {exc}")
        return 3
    verb = "Brought in" if args.apply else "Would change"
    print(f"Base {result.current} -> {result.latest}. {verb} {len(result.changed)} file(s):")
    for status, path in result.changed:
        print(f"  {'new' if status == 'A' else 'changed'}: {path}")
    if result.new_packages:
        print("Add to pyproject.toml, then run launch.bat: " + ", ".join(result.new_packages))
    if result.new_ignore_lines:
        print("Add to .gitignore: " + ", ".join(result.new_ignore_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
