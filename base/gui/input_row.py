"""One input row: label, path box, Browse button, drag-and-drop.

The main window makes one row per folder / file option of the main command,
so an app that compares two files gets two rows automatically.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from base.gui.folder_dialog import choose_folder

from base.command import Option

LABEL_WIDTH = 110
ROW_MARGIN = 0


class InputRow(QWidget):
    """Emits path_chosen(path) when the user picks, drops or types a path."""

    path_chosen = Signal(str)

    def __init__(self, option: Option, parent=None):
        super().__init__(parent)
        self.option = option
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self.name_label = QLabel(f"{self.option.label}:")
        self.path_input = QLineEdit()
        self.browse_button = QPushButton("Browse...")

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.row_layout = QHBoxLayout(self)
        self.row_layout.setContentsMargins(ROW_MARGIN, ROW_MARGIN, ROW_MARGIN, ROW_MARGIN)
        self.row_layout.addWidget(self.name_label)
        self.row_layout.addWidget(self.path_input, 1)
        self.row_layout.addWidget(self.browse_button)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.browse_button.clicked.connect(self._on_browse_button_clicked)
        self.path_input.editingFinished.connect(self._on_path_input_editing_finished)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.name_label.setFixedWidth(LABEL_WIDTH)

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.setAcceptDrops(True)
        kind = "folder" if self.option.kind == "folder" else "file"
        self.path_input.setPlaceholderText(f"Choose a {kind} or drag it here")
        self.path_input.setToolTip(self.option.help)

    # --- Business Logic ---
    def path(self) -> str:
        return self.path_input.text().strip()

    def set_path(self, path: str) -> None:
        self.path_input.setText(path)
        self.path_chosen.emit(path)

    def _on_browse_button_clicked(self) -> None:
        start = self.path()
        if self.option.kind == "folder":
            path = choose_folder(self, f"Choose {self.option.label.lower()}", start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, f"Choose {self.option.label.lower()}", start)
        if path:
            self.set_path(str(Path(path)))

    def _on_path_input_editing_finished(self) -> None:
        self.path_chosen.emit(self.path())

    def dragEnterEvent(self, event):  # noqa: N802 (Qt name)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        urls = event.mimeData().urls()
        if urls:
            self.set_path(str(Path(urls[0].toLocalFile())))
