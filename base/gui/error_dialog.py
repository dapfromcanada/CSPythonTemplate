"""One window for every error and message that needs copying.

Every error shows the plain message, the details, and a "Copy details" button that puts
everything a ticket needs on the clipboard (app, version, time, command, log location,
message, technical details). Unexpected crashes come here too (install_crash_handler).
"""

from __future__ import annotations

import logging
import sys
import traceback

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from base import appinfo
from base.support import error_details

MIN_WIDTH = 560
DETAILS_HEIGHT = 160
COPIED_TEXT = "Copied ✓"

log = logging.getLogger(__name__)


class ErrorDialog(QDialog):
    """Error window with the message, details and a Copy details button."""
    def __init__(self, title: str, message: str, details: str = "", command: str = "", parent=None):
        super().__init__(parent)
        self.title = title
        self.message = message
        self.details = details
        self.command = command
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self.message_label = QLabel()
        self.details_box = QPlainTextEdit()
        self.copy_button = QPushButton("Copy details")
        self.close_button = QPushButton("Close")

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.button_layout = QHBoxLayout()
        self.button_layout.addWidget(self.copy_button)
        self.button_layout.addStretch(1)
        self.button_layout.addWidget(self.close_button)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.addWidget(self.message_label)
        self.main_layout.addWidget(self.details_box)
        self.main_layout.addLayout(self.button_layout)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.copy_button.clicked.connect(self._on_copy_button_clicked)
        self.close_button.clicked.connect(self.accept)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.setMinimumWidth(MIN_WIDTH)
        self.message_label.setWordWrap(True)
        self.details_box.setReadOnly(True)
        self.details_box.setFixedHeight(DETAILS_HEIGHT)

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.setWindowTitle(f"{appinfo.DISPLAY_NAME} — {self.title}")
        self.message_label.setText(self.message)
        self.details_box.setPlainText(self.copy_text())
        self.close_button.setDefault(True)

    # --- Business Logic ---
    def copy_text(self) -> str:
        return error_details(self.message, self.details, self.command)

    def _on_copy_button_clicked(self) -> None:
        QApplication.clipboard().setText(self.copy_text())
        self.copy_button.setText(COPIED_TEXT)


def show_error(parent, title: str, message: str, details: str = "", command: str = "") -> None:
    """Show an error with a Copy details button. Also logged."""
    log.warning("%s: %s %s", title, message, details)
    ErrorDialog(title, message, details, command, parent).exec()


def install_crash_handler() -> None:
    """Unexpected errors in the window open the error dialog instead of vanishing silently."""
    previous_hook = sys.excepthook

    def _hook(exc_type, exc, tb):
        previous_hook(exc_type, exc, tb)  # still logged by base.logs
        if QApplication.instance() is None:
            return
        try:
            details = "".join(traceback.format_exception(exc_type, exc, tb))
            ErrorDialog("Unexpected error", f"Something went wrong: {exc}", details).exec()
        except Exception:  # never crash while reporting a crash
            pass

    sys.excepthook = _hook
