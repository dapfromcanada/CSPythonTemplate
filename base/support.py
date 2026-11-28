"""Help package for tickets: recent logs + current settings in one zip.

"Get help" in the Help menu makes this on the Desktop so the user can attach it to a
ticket. It holds file paths from the logs, so it is for internal support only.
"""

from __future__ import annotations

import datetime as _dt
import zipfile
from pathlib import Path

from base import BASE_VERSION, appinfo

MAX_LOG_FILES = 3  # the current log and the two before it


def error_details(message: str, details: str = "", command: str = "") -> str:
    """The text the Copy button puts on the clipboard: everything a ticket needs."""
    from base.logs import log_path

    lines = [
        f"App: {appinfo.DISPLAY_NAME} {appinfo.VERSION} (base {BASE_VERSION})"
        + (" PROTOTYPE" if appinfo.PROTOTYPE else ""),
        f"Time: {_dt.datetime.now().replace(microsecond=0).isoformat()}",
    ]
    if command:
        lines.append(f"Command: {command}")
    lines.append(f"Log: {log_path()}")
    lines.append("")
    lines.append(f"Error: {message}")
    if details:
        lines += ["", details]
    return "\n".join(lines)


def make_help_package(dest_folder: str | Path) -> Path:
    """Zip the recent logs and the settings into dest_folder and return the zip path."""
    import yaml

    from base import rules, storage
    from base.logs import log_path

    dest = Path(dest_folder)
    dest.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = dest / f"Help_{appinfo.NAME}_{stamp}.zip"
    logs = sorted(log_path().parent.glob(f"{log_path().name}*"), key=lambda p: p.stat().st_mtime, reverse=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in logs[:MAX_LOG_FILES]:
            zf.write(path, f"logs/{path.name}")
        zf.writestr("settings.yaml", yaml.safe_dump(storage.load_settings(), sort_keys=True))
        if rules.BUILTIN_FILE.exists():
            zf.write(rules.BUILTIN_FILE, "rules.yaml")
        zf.writestr("about.txt", error_details("(no error: help package)"))
    return zip_path
