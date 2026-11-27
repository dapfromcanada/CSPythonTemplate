"""All Qt stylesheets for the base (GUI_Coding_Standards.md, section 7).

Widgets get their look from here through setObjectName() selectors.
Never set a stylesheet inline while creating a widget.
"""

from __future__ import annotations

from base import theme

# Light / dark palette colours (used by base/gui/appearance.py)
DARK = {
    "window": "#202124", "base": "#2b2d30", "alt_base": "#323438", "text": "#e8eaed",
    "button": "#323438", "highlight": "#3d6fa3", "link": "#8ab4f8", "placeholder": "#9aa0a6",
    "disabled": "#6b6f75", "light": "#45484d", "midlight": "#3a3d42", "mid": "#2a2c30",
    "dark": "#18191b", "shadow": "#0d0d0e", "tooltip": "#2b2d30", "bright": "#ff6b6b",
}
LIGHT = {
    "window": "#f3f3f3", "base": "#ffffff", "alt_base": "#f7f7f7", "text": "#1f1f1f",
    "button": "#e9e9e9", "highlight": "#2f6fb0", "link": theme.ACCENT, "placeholder": "#7a7a7a",
    "disabled": "#a0a0a0", "light": "#ffffff", "midlight": "#e3e3e3", "mid": "#b8b8b8",
    "dark": "#9e9e9e", "shadow": "#767676", "tooltip": "#ffffdc", "bright": "#c62828",
}

PROTOTYPE_BG = "#ffecb3"
PROTOTYPE_TEXT = "#7a5200"


def app_qss(dark: bool) -> str:
    """Stylesheet for the whole application."""
    disabled_bg = "#4a5563" if dark else "#9aa7b4"
    return f"""
QWidget {{ font-family: "Segoe UI", Arial; font-size: 10pt; }}
QPushButton {{ padding: 5px 14px; }}
QPushButton#primary_button {{ background: {theme.ACCENT}; color: white; border-radius: 4px; font-weight: 600; }}
QPushButton#primary_button:disabled {{ background: {disabled_bg}; color: #d0d0d0; }}
QLabel#verdict_label {{ color: white; font-size: 15pt; font-weight: 700; padding: 10px 14px; border-radius: 6px; }}
QLabel#prototype_label {{ background: {PROTOTYPE_BG}; color: {PROTOTYPE_TEXT}; padding: 2px 8px;
    border-radius: 4px; font-weight: 700; }}
QProgressBar {{ border: 1px solid {disabled_bg}; border-radius: 3px; text-align: center; min-height: 14px; }}
QProgressBar::chunk {{ background: {theme.ACCENT}; border-radius: 2px; }}
"""


def verdict_qss(status: str | None) -> str:
    """Background of the verdict banner: accent before Run, then green / amber / red."""
    colour = theme.STATUS_COLOURS.get(status or "", theme.ACCENT)
    return f"background: {colour};"


def help_css(dark: bool) -> str:
    """CSS for the help window. QTextBrowser understands only simple CSS, so pages stay plain."""
    c = DARK if dark else LIGHT
    heading = "#8ab4f8" if dark else theme.ACCENT
    say_bg = "#263445" if dark else "#eef4fa"
    rule_bg = "#3a2f1c" if dark else "#fff4e5"
    quiet = c["placeholder"]
    line = "#3c4043" if dark else "#dddddd"
    return f"""
body {{ color: {c["text"]}; font-family: "Segoe UI", Arial; font-size: 11pt; }}
h1 {{ color: {heading}; font-size: 18pt; }}
h2 {{ color: {heading}; font-size: 13pt; margin-top: 18px; }}
a {{ color: {heading}; }}
td, th {{ padding: 4px 8px; border-bottom: 1px solid {line}; }}
.say {{ background-color: {say_bg}; font-style: italic; }}
.rule {{ background-color: {rule_bg}; }}
.small {{ color: {quiet}; }}
code {{ font-family: Consolas, monospace; }}
"""
