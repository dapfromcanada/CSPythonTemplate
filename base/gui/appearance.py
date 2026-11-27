"""Light / dark mode for every app.

Setting "theme": "system" (follow Windows, the default), "light" or "dark".
Uses Qt's Fusion style with explicit palettes from styles.py, because Qt's own
default follows Windows and would make "Light" look dark on a PC set to dark mode.
Status colours (green / amber / red banner) stay the same in both modes.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from base import storage
from base.gui import styles

MODES = {"system": "Follow Windows", "light": "Light", "dark": "Dark"}

_ROLES = {
    QPalette.Window: "window", QPalette.WindowText: "text", QPalette.Base: "base",
    QPalette.AlternateBase: "alt_base", QPalette.ToolTipBase: "tooltip", QPalette.ToolTipText: "text",
    QPalette.Text: "text", QPalette.Button: "button", QPalette.ButtonText: "text",
    QPalette.BrightText: "bright", QPalette.Link: "link", QPalette.Highlight: "highlight",
    QPalette.PlaceholderText: "placeholder", QPalette.Light: "light", QPalette.Midlight: "midlight",
    QPalette.Mid: "mid", QPalette.Dark: "dark", QPalette.Shadow: "shadow",
}


def current_mode() -> str:
    """The saved appearance: system, light or dark."""
    mode = storage.get_setting("theme", "system")
    return mode if mode in MODES else "system"


def _system_is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:  # very old Qt: no way to ask, assume light
        return False


def is_dark(mode: str | None = None) -> bool:
    """True when the window should be dark right now."""
    mode = mode or current_mode()
    return _system_is_dark() if mode == "system" else mode == "dark"


def palette(dark: bool) -> QPalette:
    """The full Qt palette for light or dark mode."""
    colours = styles.DARK if dark else styles.LIGHT
    p = QPalette()
    for role, key in _ROLES.items():
        p.setColor(role, QColor(colours[key]))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(colours["disabled"]))
    return p


def apply(mode: str | None = None) -> None:
    """Apply the saved (or given) mode to the running app."""
    app = QApplication.instance()
    if app is None:
        return
    app.setStyle("Fusion")
    dark = is_dark(mode)
    app.setPalette(palette(dark))
    app.setStyleSheet(styles.app_qss(dark))


def set_mode(mode: str) -> None:
    """Save a new appearance and apply it straight away."""
    if mode not in MODES:
        raise ValueError(f"theme must be one of {list(MODES)}")
    storage.set_setting("theme", mode)
    apply(mode)


def follow_windows_changes() -> None:
    """When set to Follow Windows, switch live if the user changes Windows' theme."""
    try:
        QGuiApplication.styleHints().colorSchemeChanged.connect(
            lambda _scheme: apply() if current_mode() == "system" else None
        )
    except AttributeError:
        pass
