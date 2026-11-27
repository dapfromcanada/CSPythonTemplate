"""Reader for check-folder: lists the files in a folder. Reads only, decides nothing."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileInfo:
    """One file found in the input folder."""

    relative: str  # path inside the folder, with "/" separators (same on every PC)
    size_bytes: int


def list_files(folder: Path) -> list[FileInfo]:
    """Every file under folder, sorted by path. Never opens or changes a file."""
    return sorted(_walk(folder), key=lambda f: f.relative)


def _walk(folder: Path) -> Iterator[FileInfo]:
    for path in folder.rglob("*"):
        if path.is_file():
            yield FileInfo(str(path.relative_to(folder)).replace("\\", "/"), path.stat().st_size)
