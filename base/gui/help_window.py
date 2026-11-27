"""Help in its own app window (no browser menus).

- Stays open beside the app (not modal) and remembers its size and position.
- Follows the app's light / dark mode: the page's own <style> is replaced with ours.
- show_section("safety") jumps to <h2 id="safety"> so F1 can open the right section.
- Links to web pages open in the normal browser. "Open in browser" is there for printing.
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout

from base import appinfo, storage
from base.gui import appearance, styles

_STYLE_RE = re.compile(r"<style.*?</style>", re.IGNORECASE | re.DOTALL)
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 720
MARGIN = 6


class HelpWindow(QDialog):
    """Help page in its own window beside the app."""
    def __init__(self, page: Path, parent=None):
        super().__init__(parent)
        self.page = page
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self.view = QTextBrowser()
        self.back_button = QPushButton("Back")
        self.browser_button = QPushButton("Open in browser")
        self.close_button = QPushButton("Close")

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.button_layout = QHBoxLayout()
        self.button_layout.addWidget(self.back_button)
        self.button_layout.addStretch(1)
        self.button_layout.addWidget(self.browser_button)
        self.button_layout.addWidget(self.close_button)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.addWidget(self.view, 1)
        self.main_layout.addLayout(self.button_layout)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.back_button.clicked.connect(self.view.backward)
        self.view.backwardAvailable.connect(self.back_button.setEnabled)
        self.browser_button.clicked.connect(self._on_browser_button_clicked)
        self.close_button.clicked.connect(self.close)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.main_layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.browser_button.setToolTip("For printing or a bigger view")

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.setWindowTitle(f"{appinfo.DISPLAY_NAME} — Help")
        self.setModal(False)
        self.back_button.setEnabled(False)
        self.view.setOpenExternalLinks(True)  # web links go to the normal browser
        self.view.setSearchPaths([str(self.page.parent)])  # pictures next to the page
        geometry = storage.get_setting("help_geometry")
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        else:
            self.resize(DEFAULT_WIDTH, DEFAULT_HEIGHT)
        self.load()

    # --- Business Logic ---
    def load(self) -> None:
        """(Re)draw the page with the current light / dark colours."""
        html = _STYLE_RE.sub("", self.page.read_text(encoding="utf-8"))
        self.view.document().setDefaultStyleSheet(styles.help_css(appearance.is_dark()))
        self.view.setHtml(html)

    def show_section(self, section: str | None) -> None:
        if section:
            self.view.scrollToAnchor(section)
        else:
            self.view.verticalScrollBar().setValue(0)

    def _on_browser_button_clicked(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.page)))

    def closeEvent(self, event):  # noqa: N802 (Qt name)
        storage.set_setting("help_geometry", bytes(self.saveGeometry().toBase64()).decode())
        super().closeEvent(event)
