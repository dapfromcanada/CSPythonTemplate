"""Reads the app's identity from app/app_info.py so base code never hard-codes it."""

from __future__ import annotations

from app import app_info as _info

NAME: str = _info.NAME
DISPLAY_NAME: str = getattr(_info, "DISPLAY_NAME", _info.NAME)
VERSION: str = _info.VERSION
DESCRIPTION: str = getattr(_info, "DESCRIPTION", "")
TEAM: str = getattr(_info, "TEAM", "common")
PROTOTYPE: bool = getattr(_info, "PROTOTYPE", True)
MAIN_COMMAND: str = getattr(_info, "MAIN_COMMAND", "")
INPUT_KIND: str = getattr(_info, "INPUT_KIND", "folder")  # "folder" or "file"
AUTO_RUN: bool = getattr(_info, "AUTO_RUN", False)  # run as soon as every input is chosen (quick checks only)
