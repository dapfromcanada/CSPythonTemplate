"""Report package: the same for every app.

Each report is a plain folder (open it straight away) plus a zip of that folder
(for sharing and uploading). Both sit side by side in the results folder:

    <App>_<machine>_<YYYY-MM-DD_HHMMSS>/       the report the app and people open
    <App>_<machine>_<YYYY-MM-DD_HHMMSS>.zip    the same files, for sending
      summary.html   people: big verdict, What to do, problems table, settings used, footer
      problems.xlsx  always: only rows with a problem, for people (Excel keeps IDs like
                     20261028.090619 exactly, because every text cell is written as text)
      problems.csv   always: the same rows, exact raw values, for programs and Claude
      info.json      app, version, machine, inputs, time, settings used, column notes, checksums
      all_rows.xlsx / all_rows.csv   only when asked for

CSV rules: header row, no comment lines on top, units in column names,
one date format with the time zone stated.
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import html
import io
import json
import shutil
import socket
import zipfile
from pathlib import Path

from base import appinfo, storage, theme

MAX_HTML_ROWS = 100  # the HTML shows the worst problems; the CSV has them all


def _csv_safe(value: object) -> object:
    """Stop spreadsheet formula injection: a value like =HYPERLINK(...) taken from a
    customer file would run as a formula when the CSV is opened in Excel."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _csv_text(rows: list[dict]) -> str:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns or ["status", "item", "message"])
    writer.writeheader()
    writer.writerows({k: _csv_safe(v) for k, v in row.items()} for row in rows)
    return buf.getvalue()


def _sort_worst_first(rows: list[dict]) -> list[dict]:
    order = {"fail": 0, "warn": 1, "pass": 2}
    return sorted(rows, key=lambda r: order.get(r.get("status"), 3))


def _xlsx_bytes(rows: list[dict], settings: list[tuple[str, str, object]] | None = None) -> bytes:
    """Excel version of the rows. Text stays text (no formulas, no number guessing);
    real numbers stay numbers. Status cells are coloured."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    columns = columns or ["status", "item", "message"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Results"
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    fills = {k: PatternFill("solid", fgColor=v.lstrip("#")) for k, v in theme.STATUS_COLOURS.items()}
    for r, row in enumerate(rows, start=2):
        for c, key in enumerate(columns, start=1):
            value = row.get(key, "")
            cell = ws.cell(row=r, column=c)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                cell.value = "" if value is None else str(value)
                cell.data_type = "s"  # always text: never a formula, never mangled into a number or date
            else:
                cell.value = value
            if key == "status" and value in fills:
                cell.fill = fills[value]
                cell.font = Font(bold=True, color="FFFFFF")
    for c, key in enumerate(columns, start=1):
        width = max([len(str(key))] + [len(str(row.get(key, ""))) for row in rows[:1000]])
        ws.column_dimensions[ws.cell(row=1, column=c).column_letter].width = min(max(width + 2, 8), 80)
    ws.freeze_panes = "A2"
    if settings:
        sheet = wb.create_sheet("Settings used")
        sheet.append(["Type", "Setting", "Value"])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for kind, name, value in settings:
            sheet.append([kind, str(name), ""])
            cell = sheet.cell(row=sheet.max_row, column=3)
            cell.value = "" if value is None else str(value)
            cell.data_type = "s"  # text, never a formula
        for letter, width in (("A", 10), ("B", 40), ("C", 40)):
            sheet.column_dimensions[letter].width = width
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _flatten(data: object, prefix: str = "") -> list[tuple[str, object]]:
    """{"check": {"max_mb": 5}} -> [("check › max_mb", 5)] for a two-column table."""
    if isinstance(data, dict) and data:
        rows = []
        for key, value in data.items():
            rows += _flatten(value, f"{prefix} › {key}" if prefix else str(key))
        return rows
    if isinstance(data, list):
        if any(isinstance(v, dict) for v in data):  # a list of rules: one row each
            return [(f"{prefix} › {v.get('name', i)}" if isinstance(v, dict) else f"{prefix} › {i}",
                     _one_line(v)) for i, v in enumerate(data, start=1)]
        return [(prefix, ", ".join(str(v) for v in data))]
    return [(prefix, "" if data is None else data)]


def _one_line(value: object) -> str:
    """{"match": "**/X", "severity": "red"} -> "match: **/X · severity: red" (name is in the row label)."""
    if isinstance(value, dict):
        return " · ".join(f"{k}: {_one_line(v)}" for k, v in value.items() if k != "name")
    if isinstance(value, list):
        return ", ".join(_one_line(v) for v in value)
    return "" if value is None else str(value)


def settings_rows(answer: dict) -> list[tuple[str, str, object]]:
    """(kind, setting, value) for every setting the check used."""
    settings = answer.get("settings") or {}
    rows = [("Choice", k, v) for k, v in _flatten(settings.get("choices") or {}) if k]
    rows += [("Rule", k, v) for k, v in _flatten(settings.get("rules") or {}) if k]
    return rows


def summary_html(answer: dict) -> str:
    """The one-page HTML summary: verdict, What to do, worst problems, footer."""
    status = answer.get("status", "fail")
    words = {"pass": "✓ ALL GOOD", "warn": "! NEEDS A LOOK", "fail": "✕ PROBLEM FOUND"}[status]
    colour = theme.STATUS_COLOURS[status]
    problems = _sort_worst_first([r for r in answer.get("results", []) if r.get("status") != "pass"])
    shown = problems[:MAX_HTML_ROWS]
    todo = "".join(f"<li>{html.escape(m['text'])}</li>" for m in answer.get("messages", []))
    rows = "".join(
        f"<tr><td style='color:{theme.STATUS_COLOURS.get(r.get('status'), '#333')};font-weight:600'>"
        f"{html.escape(str(r.get('status', '')).upper())}</td>"
        f"<td>{html.escape(str(r.get('item', '')))}</td>"
        f"<td>{html.escape(str(r.get('message', '')))}</td></tr>"
        for r in shown
    )
    more = (
        f"<p class='note'>Showing the first {MAX_HTML_ROWS} of {len(problems)} problems. "
        f"All of them are in problems.csv.</p>"
        if len(problems) > MAX_HTML_ROWS
        else ""
    )
    used = "".join(
        f"<tr><td>{html.escape(kind)}</td><td>{html.escape(str(name))}</td><td>{html.escape(str(value))}</td></tr>"
        for kind, name, value in settings_rows(answer)
    )
    settings_block = (
        "<h2>Settings used</h2><table><tr><th>Type</th><th>Setting</th><th>Value</th></tr>" + used + "</table>"
        if used
        else ""
    )
    app = answer.get("app", {})
    inputs = ", ".join(html.escape(p) for p in answer.get("inputs", [])) or "none"
    prototype = "<span class='proto'>PROTOTYPE</span>" if appinfo.PROTOTYPE else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{html.escape(appinfo.DISPLAY_NAME)} report</title>
<style>
 body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #222; max-width: 1000px; }}
 .verdict {{ background: {colour}; color: white; padding: 16px 20px; border-radius: 8px; font-size: 22px; font-weight: 700; }}
 .summary {{ font-size: 16px; margin: 12px 0; }}
 h2 {{ font-size: 17px; margin-top: 24px; }}
 table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
 th, td {{ border-bottom: 1px solid #ddd; padding: 6px 8px; text-align: left; vertical-align: top; }}
 th {{ background: #f3f3f3; }}
 .note, footer {{ color: #666; font-size: 13px; }}
 footer {{ margin-top: 28px; border-top: 1px solid #ddd; padding-top: 8px; }}
 .proto {{ background: #ffecb3; color: #7a5200; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 700; }}
</style></head><body>
<p>{html.escape(appinfo.DISPLAY_NAME)} {prototype}</p>
<div class="verdict">{words}</div>
<p class="summary">{html.escape(answer.get("summary", ""))}</p>
{"<h2>What to do</h2><ul>" + todo + "</ul>" if todo else ""}
<h2>Problems</h2>
{"<table><tr><th>Status</th><th>Item</th><th>Message</th></tr>" + rows + "</table>" if rows else "<p>No problems found.</p>"}
{more}
{settings_block}
<footer>{html.escape(app.get("name", ""))} {html.escape(app.get("version", ""))}
 (base {html.escape(app.get("base_version", ""))}) · command {html.escape(answer.get("command", ""))}
 · input {inputs} · rules {html.escape(answer.get("rules", "") or "none")}
 · checked {html.escape(answer.get("generated_at", ""))}</footer>
</body></html>"""


def _report_name(machine: str) -> str:
    stamp = _dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return f"{appinfo.NAME}_{machine}_{stamp}"


def _write_zip(zip_path: Path, folders: list[Path], nest: bool) -> None:
    """Zip whole report folders. nest=True keeps each folder name inside the zip."""
    tmp = zip_path.with_name(zip_path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for folder in folders:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(folder.parent if nest else folder)
                    zf.write(f, rel.as_posix())
    tmp.replace(zip_path)  # never a half-written zip


def export_package(
    answer: dict,
    out_dir: str | Path,
    all_rows: bool = False,
    column_notes: dict | None = None,
) -> tuple[Path, Path]:
    """Write the report folder and its zip into out_dir. Returns (folder, zip)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    machine = storage.get_setting("machine_label") or socket.gethostname()
    folder = storage.ensure_inside(out_dir / _report_name(machine), out_dir)
    zip_path = folder.with_name(folder.name + ".zip")

    results = answer.get("results", [])
    problems = [r for r in results if r.get("status") != "pass"]
    files: dict[str, str | bytes] = {
        "summary.html": summary_html(answer),
        "problems.xlsx": _xlsx_bytes(problems, settings_rows(answer)),
        "problems.csv": _csv_text(problems),
    }
    if all_rows:
        files["all_rows.xlsx"] = _xlsx_bytes(results, settings_rows(answer))
        files["all_rows.csv"] = _csv_text(results)

    def _bytes(content: str | bytes) -> bytes:
        return content if isinstance(content, bytes) else content.encode("utf-8")

    info = {
        "app": answer.get("app", {}),
        "command": answer.get("command", ""),
        "status": answer.get("status", ""),
        "summary": answer.get("summary", ""),
        "rules": answer.get("rules", ""),
        "settings": answer.get("settings", {}),
        "machine": machine,
        "inputs": answer.get("inputs", []),
        "generated_at": answer.get("generated_at", ""),
        "rows_total": len(results),
        "rows_with_problems": len(problems),
        "column_notes": column_notes or {},
        "sha256": {name: hashlib.sha256(_bytes(content)).hexdigest() for name, content in files.items()},
    }
    files["info.json"] = json.dumps(info, indent=2)

    # Build in a temp folder, then rename, so a crash never leaves half a report.
    tmp_folder = folder.with_name(folder.name + ".tmp")
    if tmp_folder.exists():
        shutil.rmtree(tmp_folder)
    tmp_folder.mkdir()
    for name, content in files.items():
        (tmp_folder / name).write_bytes(_bytes(content))
    tmp_folder.replace(folder)
    _write_zip(zip_path, [folder], nest=False)
    return folder, zip_path


def is_report_folder(folder: Path) -> bool:
    """A finished report folder (has info.json, not a half-built .tmp)."""
    return folder.is_dir() and (folder / "info.json").is_file() and not folder.name.endswith(".tmp")


def zip_all_reports(results_dir: str | Path) -> tuple[Path, int]:
    """Bundle every report folder in results_dir into one zip for upload.
    Returns (zip path, number of reports). The report folders are left as they are."""
    results_dir = Path(results_dir)
    folders = sorted(f for f in results_dir.iterdir() if is_report_folder(f))
    if not folders:
        raise FileNotFoundError(f"No reports found in {results_dir}")
    stamp = _dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    zip_path = storage.ensure_inside(results_dir / f"{appinfo.NAME}_all_reports_{stamp}.zip", results_dir)
    _write_zip(zip_path, folders, nest=True)
    return zip_path, len(folders)


def verify_package(path: str | Path) -> list[str]:
    """Check a report (folder or its zip) is whole. Empty list = good."""
    path = Path(path)
    problems = []
    if path.is_dir():
        def read(name: str) -> bytes:
            return (path / name).read_bytes()
    else:
        with zipfile.ZipFile(path) as zf:  # read it all, then close (Windows locks open files)
            bad = zf.testzip()
            if bad:
                problems.append(f"{bad} is damaged")
            contents = {name: zf.read(name) for name in zf.namelist()}

        def read(name: str) -> bytes:
            return contents[name]
    info = json.loads(read("info.json"))
    for name, expected in info.get("sha256", {}).items():
        try:
            actual = hashlib.sha256(read(name)).hexdigest()
        except (KeyError, FileNotFoundError):
            problems.append(f"{name} is missing")
            continue
        if actual != expected:
            problems.append(f"{name} does not match its checksum")
    return problems
