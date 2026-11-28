"""Turn a fresh copy of the template into a new, empty app in one step.

    .venv\\Scripts\\python -m base.new_app --name DriveCheck --title "Drive Check" --initials DC

What it does, in order (CLAUDE.md "First run" calls this):
  1. Git: the clone's link to the template becomes fetch-only "template", so the app can
     get base updates but can never push to the template.
  2. Name check: refuses a name another app already uses on this computer (its AppData
     folder exists), because two apps with one name share settings, rules and logs.
  3. Clean start: removes the example commands, their core files, samples and rules.
  4. Renames the app (app_info.py, pyproject.toml, SPEC.md, README.md title) and makes its icon.

It refuses to run twice: once NAME is no longer "CSPythonTemplate" this is an app, not the template.
Afterwards there are no commands and no samples, so the tests say "add your first example".
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_NAME = "CSPythonTemplate"
NO_PUSH_URL = "NO_PUSH_this_is_the_template"

# The worked examples that ship with the template. Listed by name so nothing else is touched.
EXAMPLE_FILES = [
    "app/commands/check_folder.py",
    "app/commands/compare_files.py",
    "app/core/folder_reader.py",
    "app/core/folder_rules.py",
]
EXAMPLE_FOLDERS = ["samples/check-folder", "samples/compare-files"]
EMPTY_RULES = """\
# Built-in rules for this app (in Git). Add one section per command, e.g.
# check-something:
#   empty_file: fail
# Read them in a command with base.rules.get("check-something").
version: 1
"""


class NewAppProblem(Exception):
    """A plain-words reason the new app could not be set up."""


def settings_root() -> Path:
    """Where every app keeps its settings folder (AppData on Windows)."""
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def check_name(name: str) -> None:
    """Refuse names that are not usable or that another app on this computer already has."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{2,39}", name):
        raise NewAppProblem("The name must be 3-40 letters or digits, start with a letter, no spaces "
                            f"(e.g. DriveCheck). Got {name!r}.")
    if name.lower() == TEMPLATE_NAME.lower():
        raise NewAppProblem("That is the template's own name. Pick the new app's name.")
    for existing in settings_root().iterdir() if settings_root().is_dir() else []:
        if existing.name.lower() == name.lower():
            raise NewAppProblem(f"Another app already uses the name {name} on this computer "
                                f"({existing}). Two apps with one name would share settings, rules "
                                "and logs. Pick a different name, e.g. add V2.")


def current_name(root: Path) -> str:
    """The NAME written in app/app_info.py ("CSPythonTemplate" in a fresh copy)."""
    match = re.search(r'^NAME\s*=\s*"([^"]*)"', (root / "app" / "app_info.py").read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else ""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)


def make_template_fetch_only(root: Path) -> str:
    """origin (the template) -> fetch-only "template". Returns what happened, in plain words."""
    if shutil.which("git") is None or not (root / ".git").exists():
        return "No Git here yet; nothing to change."
    remotes = _git(root, "remote").stdout.split()
    if "origin" in remotes and "template" not in remotes:
        url = _git(root, "remote", "get-url", "origin").stdout.strip()
        if TEMPLATE_NAME.lower() not in url.lower():
            return f"origin is {url} (not the template); left as it is."
        _git(root, "remote", "rename", "origin", "template")
    if "template" in _git(root, "remote").stdout.split():
        _git(root, "remote", "set-url", "--push", "template", NO_PUSH_URL)
        return "The template link is now fetch-only (base updates yes, pushes never)."
    return "No template link found; add it later for base updates (see CLAUDE.md)."


def clean_start(root: Path) -> list[str]:
    """Remove the template's worked examples. Returns the paths removed."""
    removed = []
    for rel in EXAMPLE_FILES:
        path = root / rel
        if path.is_file():
            path.unlink()
            removed.append(rel)
    for rel in EXAMPLE_FOLDERS:
        path = root / rel
        if path.is_dir():
            shutil.rmtree(path)
            removed.append(rel + "/")
    (root / "app" / "rules.yaml").write_text(EMPTY_RULES, encoding="utf-8")
    return removed


def _replace(path: Path, pattern: str, value: str) -> None:
    text = path.read_text(encoding="utf-8")
    new, count = re.subn(pattern, lambda m: m.group(1) + value + m.group(2), text, count=1, flags=re.M)
    if count:
        path.write_text(new, encoding="utf-8")


def rename(root: Path, name: str, title: str, description: str) -> None:
    """Write the new identity everywhere it lives. MAIN_COMMAND is empty until the first command."""
    info = root / "app" / "app_info.py"
    _replace(info, r'^(NAME\s*=\s*")[^"]*(")', name)
    _replace(info, r'^(DISPLAY_NAME\s*=\s*")[^"]*(")', title)
    _replace(info, r'^(DESCRIPTION\s*=\s*")[^"]*(")', description)
    _replace(info, r'^(MAIN_COMMAND\s*=\s*")[^"]*(")', "")
    _replace(info, r'^(VERSION\s*=\s*")[^"]*(")', "0.1.0")
    _replace(root / "pyproject.toml", r'^(name\s*=\s*")[^"]*(")', name.lower())
    _replace(root / "pyproject.toml", r'^(description\s*=\s*")[^"]*(")', description)
    _replace(root / "SPEC.md", r"^(# SPEC — ).*()$", title)
    _replace(root / "README.md", r"^(# ).*()$", title)


def make_icon(root: Path, initials: str) -> str:
    """Draw the icon with the app's own Python (needs the window toolkit from launch.bat)."""
    done = subprocess.run([sys.executable, "-m", "base.gui.make_icon", "--text", initials],
                          cwd=root, capture_output=True, text=True)
    return "Icon made: app/icon.ico" if done.returncode == 0 else f"Icon not made: {done.stderr.strip()[-200:]}"


def main(argv: list[str] | None = None) -> int:
    """Run the steps; print one plain line per step. Exit 0 = done, 3 = refused (nothing changed)."""
    parser = argparse.ArgumentParser(description="Turn this template copy into a new empty app.")
    parser.add_argument("--name", required=True, help="No spaces, e.g. DriveCheck")
    parser.add_argument("--title", required=True, help='Shown in the window, e.g. "Drive Check"')
    parser.add_argument("--initials", required=True, help="2-3 letters for the icon, e.g. DC")
    parser.add_argument("--description", default="", help="One line: what the app does")
    parser.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    parser.add_argument("--no-icon", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if current_name(root) != TEMPLATE_NAME:
            raise NewAppProblem(f"This is already the app {current_name(root)!r}, not a fresh template copy.")
        check_name(args.name)
    except NewAppProblem as exc:
        print(f"NOT DONE: {exc}")
        return 3
    print(make_template_fetch_only(root))
    removed = clean_start(root)
    print(f"Removed the template examples: {', '.join(removed) or 'none found'}")
    rename(root, args.name, args.title, args.description or f"{args.title}.")
    print(f"Renamed to {args.name} ({args.title}).")
    if not args.no_icon:
        print(make_icon(root, args.initials))
    print("Next: add the first command and its first example (tests say so until you do).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
