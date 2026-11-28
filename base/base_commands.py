"""Commands every app gets for free (reserved names)."""

from __future__ import annotations

import importlib
import platform
import sys
from pathlib import Path

from base import BASE_VERSION, appinfo, storage
from base.answer import error_answer, make_answer, worst_status
from base.command import Option, all_commands, command, is_new_verb


@command("version", "Show the app and base version.", base=True)
def version() -> dict:
    """Report the app, version and base version."""
    return make_answer(
        "pass",
        f"{appinfo.DISPLAY_NAME} {appinfo.VERSION} (base {BASE_VERSION})"
        + (" PROTOTYPE" if appinfo.PROTOTYPE else ""),
    )


@command("doctor", "Check this computer has what the app needs.", base=True)
def doctor() -> dict:
    """Check Python, the window toolkit and the settings folder; say what is missing."""
    rows = []
    ok = sys.version_info >= (3, 12)
    rows.append({"status": "pass" if ok else "fail", "item": "Python",
                 "message": f"Python {platform.python_version()}" + ("" if ok else " is too old, need 3.12")})
    try:
        importlib.import_module("PySide6")
        rows.append({"status": "pass", "item": "PySide6", "message": "Window toolkit is installed"})
    except ImportError:
        rows.append({"status": "fail", "item": "PySide6",
                     "message": "Window toolkit is missing. Run launch.bat again."})
    try:
        storage.save_settings(storage.load_settings())
        rows.append({"status": "pass", "item": "Settings folder", "message": str(storage.appdata_dir())})
    except OSError as exc:
        rows.append({"status": "fail", "item": "Settings folder", "message": f"Can't write settings: {exc}"})
    status = worst_status(r["status"] for r in rows)
    words = {"pass": "Everything the app needs is here.", "warn": "Mostly fine, see below.",
             "fail": "Something is missing, see below."}
    return make_answer(status, words[status], results=rows)


@command("commands", "List every command this app has.", base=True)
def commands_list() -> dict:
    """List every command, marking base commands and new verbs."""
    rows = []
    for name, cmd in sorted(all_commands().items()):
        note = "base" if cmd.base else ("app, new verb (review at release)" if is_new_verb(name) else "app")
        rows.append({"status": "pass", "item": name, "message": cmd.help, "kind": note})
    return make_answer("pass", f"{len(rows)} commands.", results=rows)


@command(
    "config",
    "Show settings, or change one with --set key=value. Never store passwords here.",
    options=[Option("set", "key=value to change", kind="text", required=False)],
    base=True,
)
def config(set: str | None = None) -> dict:  # noqa: A002 - matches the option name
    """Show the settings, or change one. Refuses anything that looks like a password."""
    if set:
        if "=" not in set:
            return error_answer("Use --set key=value")
        key, value = set.split("=", 1)
        if any(word in key.lower() for word in ("password", "token", "secret", "key")) and key != "machine_label":
            return error_answer("Passwords, tokens and keys are never stored in settings.")
        storage.set_setting(key.strip(), value.strip())
    settings = storage.load_settings()
    rows = [{"status": "pass", "item": k, "message": str(v)} for k, v in sorted(settings.items())
            if k != "window_geometry"]
    return make_answer("pass", f"Settings file: {storage.appdata_dir() / 'settings.json'}", results=rows)


@command(
    "export-report",
    "Save the last result as a report folder (plus a zip for sharing) next to the data.",
    options=[
        Option("output-folder", "Save here instead of next to the data", kind="folder", required=False),
        Option("all-rows", "Also include every row, not just problems", kind="flag", required=False),
    ],
    base=True,
)
def export_report(output_folder: str | None = None, all_rows: bool = False) -> dict:
    """Save the last answer as a report folder and its zip next to the data (or in output_folder)."""
    from base import report

    last = storage.load_last_answer()
    if not last:
        return error_answer("Nothing to report yet. Run a check first.")
    try:
        if output_folder:
            out = Path(output_folder)
        elif last.get("inputs"):
            out = storage.output_dir_for(last["inputs"][0])
        else:
            return error_answer("No input folder known. Choose where to save with --output-folder.")
        folder, zip_path = report.export_package(last, out, all_rows=all_rows)
    except (storage.OutputNotWritable, OSError) as exc:
        return error_answer(str(exc))
    rows = [
        {"status": "pass", "item": "report", "message": str(folder / "summary.html")},
        {"status": "pass", "item": "zip", "message": str(zip_path)},
    ]
    return make_answer("pass", f"Report saved: {folder}  (zip for sharing: {zip_path.name})", results=rows)


@command(
    "zip-reports",
    "Put every report in a results folder into one zip for sharing or upload.",
    options=[
        Option("results-folder", "Results folder (default: the one next to the last data)", kind="folder",
               required=False),
    ],
    base=True,
)
def zip_reports(results_folder: str | None = None) -> dict:
    """Bundle every report folder in the results folder into one zip. Report folders are not changed."""
    from base import report

    try:
        if results_folder:
            folder = Path(results_folder)
        else:
            last = storage.load_last_answer()
            if not last or not last.get("inputs"):
                return error_answer("No results folder known. Choose one with --results-folder.")
            folder = storage.output_dir_for(last["inputs"][0])
        zip_path, count = report.zip_all_reports(folder)
    except (storage.OutputNotWritable, OSError) as exc:
        return error_answer(str(exc))
    row = {"status": "pass", "item": "zip", "message": str(zip_path)}
    return make_answer("pass", f"Zipped {count} report(s): {zip_path}", results=[row])


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


@command(
    "selftest",
    "Run every example in samples/ and check the answers. Used to prove a build works.",
    options=[
        Option("samples-folder", "Folder of examples (default: the app's samples)", kind="folder", required=False),
        Option("output-file", "Also write the summary here (a windowed exe has no console)", kind="text",
               required=False),
    ],
    base=True,
)
def selftest(samples_folder: str | None = None, output_file: str | None = None) -> dict:
    """Run every sample example and check the answers; optionally write a summary file."""
    from base.selftest import check_example, find_examples

    folder = Path(samples_folder) if samples_folder else SAMPLES_DIR
    examples = find_examples(folder)
    if not examples:
        answer = error_answer(f"No examples found in {folder}")
    else:
        rows = []
        for expected in examples:
            result = check_example(expected)
            rows.append({"status": "pass" if result.ok else "fail", "item": result.name,
                         "message": "matches the agreed answer" if result.ok else result.problem})
        failed = sum(1 for r in rows if r["status"] == "fail")
        summary = (f"All {len(rows)} examples give the agreed answer." if not failed
                   else f"{failed} of {len(rows)} examples give the wrong answer.")
        answer = make_answer("fail" if failed else "pass", summary, results=rows)
    if output_file:
        lines = [f"{appinfo.NAME} {appinfo.VERSION} selftest: {answer['status'].upper()} - {answer['summary']}"]
        lines += [f"  [{r['status']}] {r['item']}: {r['message']}" for r in answer["results"]]
        Path(output_file).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return answer



@command(
    "show-system",
    "Read-only scan of this computer: hardware, Windows, known SDKs and devices.",
    options=[Option("manuals-folder", "Manuals folder (its known_software.yaml is used)",
                    kind="folder", required=False)],
    base=True,
)
def show_system(manuals_folder: str | None = None) -> dict:
    """Scan this computer and write _local/system.md for Claude; nothing is changed."""
    from base import system_scan

    manuals = manuals_folder or storage.get_setting("manuals_folder")
    if manuals_folder:
        storage.set_setting("manuals_folder", str(Path(manuals_folder)))  # remembered for next time
    known = system_scan.load_known(manuals)
    facts = system_scan.collect()
    found = system_scan.match(known, facts)
    out = Path(__file__).resolve().parents[1] / "_local" / "system.md"  # _local/ is never in Git
    out.parent.mkdir(exist_ok=True)
    out.write_text(system_scan.render(facts, found, known), encoding="utf-8")
    rows = [{"status": "pass", "item": f.name, "message": f"{f.where}: {f.detail}"} for f in found]
    messages = [{"level": "info", "text": f"Full report: {out}"}]
    if not manuals:
        messages.append({"level": "info", "text": "No manuals folder given, so only the built-in list was used."})
    return make_answer("pass", f"Scanned {facts.get('computer', 'this computer')}: "
                       f"{len(found)} known item(s) found.", rows, messages)
