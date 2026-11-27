"""Rules for check-folder: decide pass / warn / fail for one file.

The thresholds come from the "check-folder" section of app/rules.yaml, so the
domain expert can change them without touching code.
"""

from __future__ import annotations

from app.core.folder_reader import FileInfo

BYTES_PER_MB = 1_000_000


def judge(file: FileInfo, rules: dict) -> dict | None:
    """One result row for a file, or None if the file should be ignored."""
    name = file.relative.rsplit("/", 1)[-1]
    if name in rules["ignore_names"]:
        return None
    if file.size_bytes == 0:
        return _row(file, rules["empty_file"], "File is empty")
    if file.size_bytes > rules["large_file_mb"] * BYTES_PER_MB:
        size_mb = file.size_bytes / BYTES_PER_MB
        return _row(file, rules["large_file"], f"File is large ({size_mb:,.0f} MB)")
    return _row(file, "pass", "OK")


def _row(file: FileInfo, status: str, message: str) -> dict | None:
    if status == "ignore":  # a rule set to ignore removes the row altogether
        return None
    return {"status": status, "item": file.relative, "message": message, "size_bytes": file.size_bytes}
