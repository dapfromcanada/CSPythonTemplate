"""Safe readers for common file types, and a checkpoint for long runs.

Every input is UNTRUSTED (a customer's file, a vehicle's export). So every reader:
  - refuses files bigger than a limit instead of running out of memory,
  - gives a plain error naming the file (FileProblem), never a crash or a silent empty result,
  - only reads; nothing here ever writes to an input.

    read_text   plain text, UTF-8 with a fallback for old Windows files
    read_json   JSON
    read_yaml   YAML (safe_load: never runs code from the file)
    read_xml    XML with DOCTYPE / entities refused (blocks "billion laughs" and file-stealing tricks)
    read_csv    CSV as a list of dicts (header row required)
    read_ini    INI / config files, no variable expansion

    Checkpoint  SQLite record of finished items, so a run of 80,000 images can resume after a crash.
"""

from __future__ import annotations

import configparser
import csv
import io
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

DEFAULT_MAX_MB = 200
_DANGEROUS_XML = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class FileProblem(ValueError):
    """A file can't be read. The message is plain words and names the file."""


def _read_bytes(path: str | Path, max_mb: float) -> bytes:
    p = Path(path)
    if not p.is_file():
        raise FileProblem(f"File not found: {p}")
    size_mb = p.stat().st_size / 1_000_000
    if size_mb > max_mb:
        raise FileProblem(f"{p.name} is {size_mb:,.0f} MB, more than the {max_mb:,.0f} MB this reader allows")
    return p.read_bytes()


def read_text(path: str | Path, max_mb: float = DEFAULT_MAX_MB) -> str:
    """Read a text file, trying UTF-8 then the old Windows character set."""
    raw = _read_bytes(path, max_mb)
    for encoding in ("utf-8-sig", "cp1252"):  # cp1252: older Windows tools
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_json(path: str | Path, max_mb: float = DEFAULT_MAX_MB):
    """Read a JSON file; a broken file gives a plain FileProblem naming the line."""
    try:
        return json.loads(read_text(path, max_mb))
    except json.JSONDecodeError as exc:
        raise FileProblem(f"{Path(path).name} is not valid JSON (line {exc.lineno}): {exc.msg}") from exc


def read_yaml(path: str | Path, max_mb: float = DEFAULT_MAX_MB):
    """Read a YAML file safely (never runs code from the file)."""
    try:
        return yaml.safe_load(read_text(path, max_mb))
    except yaml.YAMLError as exc:
        raise FileProblem(f"{Path(path).name} is not valid YAML: {exc}") from exc


def read_xml(path: str | Path, max_mb: float = DEFAULT_MAX_MB) -> ET.Element:
    """Parse XML safely. Files with a DOCTYPE or ENTITY declaration are refused."""
    raw = _read_bytes(path, max_mb)
    if _DANGEROUS_XML.search(raw):
        raise FileProblem(f"{Path(path).name} declares a DOCTYPE or entities, which this app refuses for safety")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise FileProblem(f"{Path(path).name} is not valid XML: {exc}") from exc


def read_csv(path: str | Path, max_mb: float = DEFAULT_MAX_MB, max_rows: int = 5_000_000) -> list[dict]:
    """Read a CSV with a header row as a list of dicts, with a row limit."""
    text = read_text(path, max_mb)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise FileProblem(f"{Path(path).name} has no header row")
    rows = []
    for i, row in enumerate(reader, start=1):
        if i > max_rows:
            raise FileProblem(f"{Path(path).name} has more than {max_rows:,} rows")
        rows.append(row)
    return rows


def read_ini(path: str | Path, max_mb: float = 10) -> configparser.ConfigParser:
    """Read an INI / config file with variable expansion turned off."""
    parser = configparser.ConfigParser(interpolation=None)  # no ${...} expansion tricks
    try:
        parser.read_string(read_text(path, max_mb), source=str(path))
    except configparser.Error as exc:
        raise FileProblem(f"{Path(path).name} is not a valid INI file: {exc}") from exc
    return parser


class Checkpoint:
    """Remembers which items a long run has finished, in a small SQLite file.

        with Checkpoint(out_folder / "progress.sqlite") as cp:
            for image in images:
                if cp.is_done(image.name):
                    continue            # finished before the crash / Cancel
                check(image)
                cp.done(image.name, "pass")

    Keep the file in the app's output folder (never next to the input data).
    """

    COMMIT_EVERY = 500  # write to disk in batches: fast, and loses at most this many on a crash

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._db = sqlite3.connect(self.path)
        self._db.execute("CREATE TABLE IF NOT EXISTS done (item TEXT PRIMARY KEY, result TEXT)")
        self._pending = 0

    def is_done(self, item: str) -> bool:
        return self._db.execute("SELECT 1 FROM done WHERE item = ?", (item,)).fetchone() is not None

    def done(self, item: str, result: str = "") -> None:
        self._db.execute("INSERT OR REPLACE INTO done (item, result) VALUES (?, ?)", (item, result))
        self._pending += 1
        if self._pending >= self.COMMIT_EVERY:
            self.save()

    def count(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM done").fetchone()[0]

    def results(self) -> dict[str, str]:
        return dict(self._db.execute("SELECT item, result FROM done"))

    def save(self) -> None:
        self._db.commit()
        self._pending = 0

    def close(self) -> None:
        self.save()
        self._db.close()

    def __enter__(self) -> Checkpoint:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
