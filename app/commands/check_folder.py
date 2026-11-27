"""Example command (pattern 1): one folder input, results are files.

check-folder: look through a folder (read-only) and flag empty or very large files.
Replace it with the app's real commands. It shows the pattern every command follows:
  - the command is THIN: take inputs, call app/core, return one answer
  - the reader (app/core/folder_reader.py) only reads; the rules
    (app/core/folder_rules.py + app/rules.yaml) decide pass / warn / fail
  - only reads the input, never changes it
  - says what step it's on and reports progress, and stops cleanly on Cancel
  - an empty folder is a warning, never a quiet pass
"""

from __future__ import annotations

from pathlib import Path

from app.core import folder_reader, folder_rules
from base import rules
from base.answer import error_answer, make_answer, worst_status
from base.command import Option, RunContext, command


@command(
    "check-folder",
    "Look through a folder and flag empty or very large files.",
    options=[Option("input-folder", "The folder to check (it is never changed)", kind="folder")],
)
def check_folder(input_folder: str, ctx: RunContext | None = None) -> dict:
    """Check every file in the folder against the check-folder rules."""
    ctx = ctx or RunContext()
    folder = Path(input_folder).resolve()  # full path, so reports show exactly what was checked
    if not folder.is_dir():
        return error_answer(f"Folder not found: {folder}", [str(folder)])

    ctx.status("Listing files")
    files = folder_reader.list_files(folder)
    file_rules = rules.get("check-folder")

    ctx.status("Checking files")
    rows = []
    for i, file in enumerate(files, start=1):
        if ctx.cancelled():
            return make_answer(
                "warn", f"Stopped after {i - 1} of {len(files)} files.", rows, inputs=[str(folder)],
                messages=[{"level": "warn", "text": "The check was cancelled. Run it again to finish."}],
            )
        row = folder_rules.judge(file, file_rules)
        if row is not None:
            rows.append(row)
        ctx.progress(i, len(files), file.relative)

    if not rows:
        return make_answer("warn", "The folder has no files to check.", rows, inputs=[str(folder)],
                           messages=[{"level": "warn", "text": "Check you chose the right folder."}])
    status = worst_status(r["status"] for r in rows)
    problems = sum(1 for r in rows if r["status"] != "pass")
    if problems:
        summary = f"{problems} problem file(s) out of {len(rows)}."
        messages = [{"level": status, "text": "Copy the problem files from the source again, then check again."}]
    else:
        summary = f"All {len(rows)} files look good."
        messages = []
    return make_answer(status, summary, rows, messages, inputs=[str(folder)])
