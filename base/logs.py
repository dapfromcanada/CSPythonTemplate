"""Logging: one JSON entry per line, rotated, kept in AppData.

Prototypes log heavily (every command, click, file chosen, step and error) because
that is when evidence matters most. The "Detailed logging" setting (Settings window)
turns the extra detail on or off; it starts ON for prototypes and OFF for releases.

Logs stay on this machine. They may contain file paths, so never log file contents,
passwords, tokens or keys.
"""

from __future__ import annotations

import json
import logging
import sys
from logging.handlers import RotatingFileHandler

from base import appinfo, storage

MAX_BYTES = 5_000_000  # start a new file at 5 MB
BACKUPS = 5  # keep 5 old files, delete older
LOG_FILE_NAME = f"{appinfo.NAME}.jsonl"

log = logging.getLogger(__name__)


class JsonLineFormatter(logging.Formatter):
    """One JSON object per line, so a huge log can be searched without opening it."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname.lower(),
            "app": appinfo.NAME,
            "version": appinfo.VERSION,
            "where": record.name,
            "text": record.getMessage(),
        }
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def detailed() -> bool:
    """True when detailed logging is on (default: on for prototypes)."""
    return bool(storage.get_setting("detailed_logging", appinfo.PROTOTYPE))


def set_detailed(on: bool) -> None:
    """Turn detailed logging on or off and remember the choice."""
    storage.set_setting("detailed_logging", bool(on))
    logging.getLogger().setLevel(logging.DEBUG if on else logging.INFO)
    log.info("detailed logging %s", "on" if on else "off")


def log_path():
    """Where the current log file is."""
    return storage.logs_dir() / LOG_FILE_NAME


_done = False


def setup_logging() -> None:
    """Start logging once per run. Uncaught errors are logged too."""
    global _done
    if _done:
        return
    _done = True
    handler = RotatingFileHandler(log_path(), maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    handler.setFormatter(JsonLineFormatter())
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if detailed() else logging.INFO)
    root.addHandler(handler)

    previous_hook = sys.excepthook

    def _log_uncaught(exc_type, exc, tb):
        logging.getLogger("uncaught").error("unexpected error", exc_info=(exc_type, exc, tb))
        previous_hook(exc_type, exc, tb)

    sys.excepthook = _log_uncaught
    log.info("start %s %s (prototype=%s, detailed=%s)", appinfo.NAME, appinfo.VERSION, appinfo.PROTOTYPE, detailed())


def action(text: str, *args) -> None:
    """Log something the user did (click, file chosen). Kept only with detailed logging."""
    logging.getLogger("user").debug(text, *args)
