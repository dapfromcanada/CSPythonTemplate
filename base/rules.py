"""Rules and settings files (YAML).

Rules decide pass / warn / fail, so they are treated with more care than preferences.

  app/rules.yaml        BUILT-IN rules: in the app folder and in Git, set by the domain
                        expert, reviewed at release, checked by the sample tests.
  AppData/<App>/rules.yaml
                        IMPORTED rules, only if someone imported a settings file.
                        "Reset to built-in" removes it.

The app always says which rules it used (status bar, every answer, every report),
with a short fingerprint, so any result can be traced to the exact rules.

Settings files (Export / Import in the Settings menu) hold preferences + rules.
An import is checked first: same shape as the built-in rules, nothing unknown, and
the user sees what changes, with a warning for any check that gets LESS strict
(that is how a wrong GREEN sneaks in). A broken file is refused, never half-loaded.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

from base import appinfo, storage

BUILTIN_FILE = Path(__file__).resolve().parents[1] / "app" / "rules.yaml"
PREFERENCE_KEYS = ("theme", "machine_label", "ticket_url", "detailed_logging")
# How strict each status word is; used to spot an import that loosens a check.
STRICTNESS = {"ignore": 0, "info": 0, "pass": 0, "green": 0, "ok": 0,
              "warn": 1, "yellow": 1, "fail": 2, "red": 2}


class RulesError(ValueError):
    """A rules or settings file is broken or does not match this app. Message is plain words."""


@dataclass
class Change:
    """One difference between the rules in use and an imported file."""

    path: str
    old: object
    new: object
    loosens: bool  # True when a check becomes less strict

    def describe(self) -> str:
        warning = "  (LESS STRICT)" if self.loosens else ""
        return f"{self.path}: {self.old!r} → {self.new!r}{warning}"


# ---------------------------------------------------------------- loading

def _imported_file() -> Path:
    return storage.appdata_dir() / "rules.yaml"


def _load_yaml_text(text: str, source: str) -> dict:
    try:
        data = yaml.safe_load(text)  # safe_load never runs code from the file
    except yaml.YAMLError as exc:
        raise RulesError(f"{source} is not a valid YAML file: {exc}") from exc
    if not isinstance(data, dict):
        raise RulesError(f"{source} does not contain settings")
    return data


def builtin() -> dict:
    """The rules that came with the app (app/rules.yaml)."""
    if not BUILTIN_FILE.exists():
        return {}
    return _load_yaml_text(BUILTIN_FILE.read_text(encoding="utf-8"), BUILTIN_FILE.name)


def active() -> dict:
    """The rules in use: the imported copy if there is one, otherwise the built-in rules."""
    path = _imported_file()
    if path.exists():
        data = _load_yaml_text(path.read_text(encoding="utf-8"), "the imported rules")
        check_shape(data)  # an imported file that no longer fits this version is an error, not a fallback
        return data
    return builtin()


def get(section: str) -> dict:
    """One app section of the active rules, e.g. rules.get("check-folder")."""
    value = active().get(section)
    if not isinstance(value, dict):
        raise RulesError(f"The rules have no '{section}' section. Check app/rules.yaml.")
    return value


def fingerprint(data: dict) -> str:
    """Short code that changes whenever the rules change (shown on reports)."""
    text = yaml.safe_dump(data, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def describe() -> str:
    """Which rules are in use, in plain words, e.g. "built-in (3fa2c1d0)"."""
    if not BUILTIN_FILE.exists():
        return ""
    meta = storage.get_setting("rules_import", None)
    if _imported_file().exists() and meta:
        return f"imported from {meta.get('source', '?')}, {meta.get('date', '?')} ({fingerprint(active())})"
    return f"built-in ({fingerprint(builtin())})"


# ---------------------------------------------------------------- checking

def _shape_problems(reference, candidate, path: str = "") -> list[str]:
    problems = []
    if isinstance(reference, dict):
        if not isinstance(candidate, dict):
            return [f"{path or 'rules'} should be a section"]
        for key in candidate:
            if key not in reference:
                problems.append(f"unknown setting '{path}{key}'")
        for key in reference:
            if key not in candidate:
                problems.append(f"missing setting '{path}{key}'")
            else:
                problems += _shape_problems(reference[key], candidate[key], f"{path}{key}.")
    elif isinstance(reference, list):
        if not isinstance(candidate, list):
            problems.append(f"'{path.rstrip('.')}' should be a list")
    elif isinstance(reference, bool) or isinstance(candidate, bool):
        if type(reference) is not type(candidate):
            problems.append(f"'{path.rstrip('.')}' should be yes/no")
    elif isinstance(reference, (int, float)):
        if not isinstance(candidate, (int, float)):
            problems.append(f"'{path.rstrip('.')}' should be a number")
    elif isinstance(reference, str):
        if not isinstance(candidate, str):
            problems.append(f"'{path.rstrip('.')}' should be text")
        elif reference.lower() in STRICTNESS and candidate.lower() not in STRICTNESS:
            problems.append(f"'{path.rstrip('.')}' has an unknown status '{candidate}'")
    return problems


def check_shape(data: dict) -> None:
    """Refuse rules that don't have exactly the shape of the built-in rules."""
    problems = _shape_problems(builtin(), data)
    if problems:
        raise RulesError("These rules don't fit this app: " + "; ".join(problems[:5]))


def _named(items) -> dict | None:
    """A list of rules that each have a "name" -> {name: rule}; anything else -> None."""
    if isinstance(items, list) and items and all(isinstance(i, dict) and "name" in i for i in items):
        return {i["name"]: i for i in items}
    return None


def differences(old, new, path: str = "") -> list[Change]:
    """Every value that differs between two rule sets, marking checks that get less strict.

    Lists of named rules are compared rule by rule, so "red -> ignore" inside a list is
    caught. A removed rule counts as less strict: its check no longer happens.
    """
    changes = []
    if isinstance(old, dict) and isinstance(new, dict):
        for key in old:
            if key in new:
                changes += differences(old[key], new[key], f"{path}{key}.")
        return changes
    old_named, new_named = _named(old), _named(new)
    if old_named is not None and new_named is not None:
        for name, rule in old_named.items():
            if name in new_named:
                changes += differences(rule, new_named[name], f"{path}{name}.")
            else:
                changes.append(Change(f"{path}{name}", rule, None, True))
        for name, rule in new_named.items():
            if name not in old_named:
                changes.append(Change(f"{path}{name}", None, rule, False))
        return changes
    if old != new:
        loosens = (isinstance(old, str) and isinstance(new, str)
                   and STRICTNESS.get(new.lower(), 0) < STRICTNESS.get(old.lower(), 0))
        changes.append(Change(path.rstrip("."), old, new, loosens))
    return changes


# ---------------------------------------------------------------- export / import

def settings_yaml() -> str:
    """Preferences + active rules as one YAML text (what Export settings writes)."""
    data = {
        "app": appinfo.NAME,
        "app_version": appinfo.VERSION,
        "exported": _dt.datetime.now().replace(microsecond=0).isoformat(),
        "rules_in_use": describe(),
        "preferences": {k: storage.get_setting(k) for k in PREFERENCE_KEYS if storage.get_setting(k) is not None},
        "rules": active(),
    }
    header = f"# {appinfo.DISPLAY_NAME} settings. Import with Settings > Import settings.\n"
    return header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def export_settings(path: str | Path) -> Path:
    """Write preferences + active rules to a YAML file."""
    path = Path(path)
    path.write_text(settings_yaml(), encoding="utf-8")
    return path


@dataclass
class ImportPlan:
    """A checked settings file, ready to apply, with what it would change."""

    source: Path
    preferences: dict
    rules: dict
    changes: list[Change]

    @property
    def loosened(self) -> list[Change]:
        return [c for c in self.changes if c.loosens]


def plan_import(path: str | Path) -> ImportPlan:
    """Read and check a settings file. Raises RulesError (plain words) if it can't be used."""
    path = Path(path)
    data = _load_yaml_text(path.read_text(encoding="utf-8"), path.name)
    if data.get("app") != appinfo.NAME:
        raise RulesError(f"{path.name} is for '{data.get('app')}', not {appinfo.NAME}.")
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise RulesError(f"{path.name} has no rules section.")
    if rules:
        check_shape(rules)
    preferences = {k: v for k, v in (data.get("preferences") or {}).items() if k in PREFERENCE_KEYS}
    return ImportPlan(path, preferences, rules, differences(active(), rules) if rules else [])


def apply_import(plan: ImportPlan) -> None:
    """Apply a checked import: preferences, and rules unless they equal the built-in ones."""
    for key, value in plan.preferences.items():
        storage.set_setting(key, value)
    if plan.rules:
        if plan.rules == builtin():
            reset_to_builtin()
        else:
            _imported_file().write_text(yaml.safe_dump(plan.rules, sort_keys=False), encoding="utf-8")
            storage.set_setting("rules_import", {"source": plan.source.name,
                                                 "date": _dt.date.today().isoformat()})


def reset_to_builtin() -> None:
    """Go back to the rules that came with the app."""
    path = _imported_file()
    if path.exists():
        path.unlink()  # our own copy in AppData, never user data
    storage.set_setting("rules_import", None)
