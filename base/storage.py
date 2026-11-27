"""Folders and files.

Rules (shared contract, safety):
  - Input data is read-only. The app never changes, moves or deletes it.
  - Results go in ONE folder the app creates next to the data:  E:\\_AppName\\
  - Logs and settings live in the user's hidden AppData folder, not the app folder.
  - Never write a password, token or key into settings or code.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from base import appinfo


class OutputNotWritable(Exception):
    """The data drive is read-only or full. The app must say so and ask where to save."""


def appdata_dir() -> Path:
    """The app's hidden settings folder (AppData on Windows)."""
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = root / appinfo.NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    """Where log files go."""
    path = appdata_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------- settings

def _settings_file() -> Path:
    return appdata_dir() / "settings.json"


def load_settings() -> dict:
    """All saved settings (empty if none yet or the file is damaged)."""
    try:
        return json.loads(_settings_file().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_settings(settings: dict) -> None:
    """Save all settings safely (never leaves half a file)."""
    _atomic_write_text(_settings_file(), json.dumps(settings, indent=2))


def get_setting(key: str, default=None):
    """One setting, or default."""
    return load_settings().get(key, default)


def set_setting(key: str, value) -> None:
    """Change and save one setting."""
    settings = load_settings()
    settings[key] = value
    save_settings(settings)


# ---------------------------------------------------------------- last answer

def save_last_answer(answer: dict) -> None:
    """Keep the last answer so Export report can package it."""
    _atomic_write_text(appdata_dir() / "last_answer.json", json.dumps(answer, indent=2))


def load_last_answer() -> dict | None:
    """The last answer, or None."""
    try:
        return json.loads((appdata_dir() / "last_answer.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------- output next to the data

def output_dir_for(data_path: str | Path) -> Path:
    """The app's own results folder next to the data.

    E:\\20261028          -> E:\\_AppName
    E:\\20261028\\a.xml   -> E:\\_AppName
    E:\\  (drive root)    -> E:\\_AppName
    """
    p = Path(data_path).resolve()
    folder = p if p.is_dir() else p.parent
    parent = folder if folder.parent == folder else folder.parent
    out = parent / f"_{appinfo.NAME}"
    try:
        out.mkdir(parents=True, exist_ok=True)
        probe = out / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise OutputNotWritable(
            f"Can't save results next to the data in {parent}. "
            f"The drive may be read-only or full. Choose another folder. ({exc})"
        ) from exc
    return out


def new_dated_folder(parent: str | Path, kind: str) -> Path:
    """Create a NEW folder for a saved result, e.g. a calibration:
        <parent>/20261127_093000_Boresight
    Never reuses or overwrites an existing folder, so a bad result can always be rolled back.
    """
    import datetime as _dt
    import re as _re

    if not _re.fullmatch(r"[A-Za-z0-9]+", kind):
        raise ValueError("kind must be letters and digits only, e.g. 'Boresight'")
    parent = Path(parent)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = parent / f"{stamp}_{kind}"
    n = 2
    while folder.exists():
        folder = parent / f"{stamp}_{kind}_{n}"
        n += 1
    folder.mkdir(parents=True)
    return folder


def ensure_inside(path: str | Path, allowed_root: str | Path) -> Path:
    """Refuse to write anywhere except inside the app's own output folder."""
    p = Path(path).resolve()
    root = Path(allowed_root).resolve()
    if p != root and root not in p.parents:
        raise PermissionError(f"Refusing to write outside {root}: {p}")
    return p


def _atomic_write_text(path: Path, text: str) -> None:
    """Write to a temp file then swap, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
