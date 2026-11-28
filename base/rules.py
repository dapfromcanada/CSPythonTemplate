"""The app's rules (app/rules.yaml): the values that decide pass / warn / fail.

The rules file is part of the spec. The domain expert sets the values with Claude, they
live in Git next to the code, and the sample tests check them. The programmer reviews
them at hardening. There is no import / export in a beta: one file, in one place.

Every answer and report says which rules it used, with a short fingerprint, so any
result can be traced to the exact rules (the fingerprint changes when any value changes).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

BUILTIN_FILE = Path(__file__).resolve().parents[1] / "app" / "rules.yaml"


class RulesError(ValueError):
    """The rules file is broken or has no section for a command. Message is plain words."""


def builtin() -> dict:
    """The rules in app/rules.yaml ({} if the app has none yet)."""
    if not BUILTIN_FILE.exists():
        return {}
    try:
        data = yaml.safe_load(BUILTIN_FILE.read_text(encoding="utf-8"))  # never runs code
    except yaml.YAMLError as exc:
        raise RulesError(f"app/rules.yaml is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise RulesError("app/rules.yaml does not contain rules")
    return data


def get(section: str) -> dict:
    """One command's section of the rules, e.g. rules.get("check-folder")."""
    value = builtin().get(section)
    if not isinstance(value, dict):
        raise RulesError(f"The rules have no '{section}' section. Check app/rules.yaml.")
    return value


def fingerprint(data: dict) -> str:
    """Short code that changes whenever the rules change (shown on answers and reports)."""
    text = yaml.safe_dump(data, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def describe() -> str:
    """Which rules are in use, in plain words, e.g. "app/rules.yaml (3fa2c1d0)"."""
    if not BUILTIN_FILE.exists():
        return ""
    return f"app/rules.yaml ({fingerprint(builtin())})"
