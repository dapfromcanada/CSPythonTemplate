"""Settings window: the same General tab in every app, plus an optional app tab.

An app adds its own settings by creating app/panels/settings_panel.py with
    def make_settings_panel() -> QWidget      # the widget must have save()
Never store passwords, tokens or keys in settings.
"""

from __future__ import annotations

import importlib

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from base import appinfo, logs, storage
from base.gui import appearance

MIN_WIDTH = 520


class SettingsDialog(QDialog):
    """The Settings window: General tab plus the app's own tab if it has one."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self.tabs = QTabWidget()
        self.general_tab = QWidget()
        self.theme_combo = QComboBox()
        self.machine_input = QLineEdit()
        self.ticket_input = QLineEdit()
        self.detailed_logging_check = QCheckBox("Detailed logging (every click, file and step)")
        self.where_label = QLabel("")
        self.app_panel = self._create_app_panel_widget()
        self.button_box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.form_layout = QFormLayout(self.general_tab)
        self.form_layout.addRow("Appearance:", self.theme_combo)
        self.form_layout.addRow("Machine name on reports:", self.machine_input)
        self.form_layout.addRow("Get help link:", self.ticket_input)
        self.form_layout.addRow("Logging:", self.detailed_logging_check)
        self.form_layout.addRow(self.where_label)
        self.tabs.addTab(self.general_tab, "General")
        if self.app_panel is not None:
            self.tabs.addTab(self.app_panel, appinfo.DISPLAY_NAME)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.addWidget(self.tabs)
        self.main_layout.addWidget(self.button_box)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.button_box.accepted.connect(self._on_button_box_accepted)
        self.button_box.rejected.connect(self.reject)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.setMinimumWidth(MIN_WIDTH)
        self.where_label.setWordWrap(True)
        self.machine_input.setPlaceholderText("e.g. ARAN42 (blank = computer name)")
        self.ticket_input.setPlaceholderText("Link to the ticket system")

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.setWindowTitle(f"{appinfo.DISPLAY_NAME} settings")
        for key, words in appearance.MODES.items():
            self.theme_combo.addItem(words, key)
        self.theme_combo.setCurrentIndex(list(appearance.MODES).index(appearance.current_mode()))
        self.machine_input.setText(storage.get_setting("machine_label", ""))
        self.ticket_input.setText(storage.get_setting("ticket_url", ""))
        self.detailed_logging_check.setChecked(logs.detailed())
        self.where_label.setText(f"Settings and logs are kept in:\n{storage.appdata_dir()}")

    # --- Business Logic ---
    @staticmethod
    def _create_app_panel_widget():
        try:
            module = importlib.import_module("app.panels.settings_panel")
        except ModuleNotFoundError:
            return None
        return module.make_settings_panel()

    def _on_button_box_accepted(self) -> None:
        storage.set_setting("machine_label", self.machine_input.text().strip())
        storage.set_setting("ticket_url", self.ticket_input.text().strip())
        appearance.set_mode(self.theme_combo.currentData())
        if self.detailed_logging_check.isChecked() != logs.detailed():
            logs.set_detailed(self.detailed_logging_check.isChecked())
        if self.app_panel is not None and hasattr(self.app_panel, "save"):
            self.app_panel.save()
        self.accept()
