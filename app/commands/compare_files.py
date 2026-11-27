"""Example command with TWO inputs and results that are not files.

compare-files: compare two text files line by line (read-only) and list the differences.
Shows the second common pattern:
  - two file options -> the window shows two input rows automatically
  - result items are lines, not files -> use ResultsView in app/panels/main_panel.py
  - an empty or unreadable file is an error, never a pass ("a wrong GREEN is the worst bug")
"""

from __future__ import annotations

from pathlib import Path

from base.answer import error_answer, make_answer
from base.command import Option, command

MAX_LINES = 1_000_000  # refuse absurd inputs rather than freeze


def _read_lines(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        raise ValueError(f"{path.name} has more than {MAX_LINES:,} lines")
    return lines


@command(
    "compare-files",
    "Compare two text files line by line and list the differences.",
    options=[
        Option("file-a", "The first file (the reference)", kind="file"),
        Option("file-b", "The second file (the one being checked)", kind="file"),
    ],
)
def compare_files(file_a: str, file_b: str) -> dict:
    """Compare file_b against file_a, line by line, and report each difference as a warning."""
    a, b = Path(file_a).resolve(), Path(file_b).resolve()
    inputs = [str(a), str(b)]
    for p in (a, b):
        if not p.is_file():
            return error_answer(f"File not found: {p}", inputs)
    lines_a, lines_b = _read_lines(a), _read_lines(b)
    if not lines_a or not lines_b:
        empty = a.name if not lines_a else b.name
        return error_answer(f"{empty} is empty, so it can't be compared.", inputs)

    rows = []
    for n in range(max(len(lines_a), len(lines_b))):
        left = lines_a[n] if n < len(lines_a) else None
        right = lines_b[n] if n < len(lines_b) else None
        if left == right:
            continue
        if left is None:
            message = f"Only in {b.name}: {right}"
        elif right is None:
            message = f"Only in {a.name}: {left}"
        else:
            message = f"{left}  →  {right}"
        rows.append({"status": "warn", "item": f"line {n + 1}", "message": message,
                     "value_a": left or "", "value_b": right or ""})

    if rows:
        return make_answer("warn", f"{len(rows)} line(s) differ.", rows, inputs=inputs,
                           messages=[{"level": "warn", "text": "Check the differences are expected."}])
    return make_answer("pass", f"The files match ({len(lines_a)} lines).", rows, inputs=inputs)
