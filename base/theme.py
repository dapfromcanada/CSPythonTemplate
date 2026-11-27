"""Colours shared by the window and the reports. No Qt here (reports are headless).

Qt stylesheets live in base/gui/styles.py. Change colours here, never inside an app.
"""

STATUS_COLOURS = {
    "pass": "#2e7d32",  # green
    "warn": "#b26a00",  # amber, dark enough for white text
    "fail": "#c62828",  # red
}

# Status words in tables need lighter shades to be readable on a dark background.
STATUS_TEXT_DARK = {
    "pass": "#81c995",
    "warn": "#fdd663",
    "fail": "#f28b82",
}

ACCENT = "#1f4e79"  # company accent (placeholder until the real one is chosen)


def status_text_colour(status: str, dark: bool) -> str:
    """Colour for a status word, lighter in dark mode so it stays readable."""
    return (STATUS_TEXT_DARK if dark else STATUS_COLOURS).get(status, "#888888")
