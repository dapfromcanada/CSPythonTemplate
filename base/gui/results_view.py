"""Plain results table: filter box, optional "Problems only", details panel.

Use it in app/panels/main_panel.py for apps whose results are not files
(e.g. comparing settings). For folder checks, use FilesView instead.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from base import theme
from base.gui import appearance

MAX_ROWS_SHOWN = 20_000  # the full list is always in the report package
TABLE_WIDTH = 700
DETAILS_WIDTH = 300
ITEM_MAX_WIDTH = 520  # long setting paths get room; beyond this the details panel shows them whole
COLUMNS = ["Status", "Item", "Message"]


class ResultsView(QWidget):
    """Plain results table panel with filter and details."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self._rows: list[dict] = []
        self.problems_only_check = QCheckBox("Problems only")
        self.filter_input = QLineEdit()
        self.count_label = QLabel("")
        self.table = QTableWidget(0, len(COLUMNS))
        self.details_view = QTextBrowser()
        self.splitter = QSplitter(Qt.Horizontal)
        self.table_box = QWidget()

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.top_layout = QHBoxLayout()
        self.top_layout.addWidget(self.problems_only_check)
        self.top_layout.addWidget(self.filter_input, 1)
        self.top_layout.addWidget(self.count_label)
        self.table_layout = QVBoxLayout(self.table_box)
        self.table_layout.setContentsMargins(0, 0, 0, 0)
        self.table_layout.addLayout(self.top_layout)
        self.table_layout.addWidget(self.table)
        self.splitter.addWidget(self.table_box)
        self.splitter.addWidget(self.details_view)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.splitter)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.problems_only_check.toggled.connect(self._populate_table)
        self.filter_input.textChanged.connect(self._populate_table)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.splitter.setSizes([TABLE_WIDTH, DETAILS_WIDTH])

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.filter_input.setPlaceholderText("Filter...")
        self.details_view.setPlaceholderText("Select a row to see details.")
        self.problems_only_check.setChecked(False)

    # --- Panel interface ---
    def show_answer(self, answer: dict) -> None:
        self._rows = list(answer.get("results", []))
        self._populate_table()

    def refresh(self) -> None:
        """Redraw, e.g. after switching light / dark mode."""
        self._populate_table()

    # --- Dynamic rows: factory + populate + clear ---
    def _create_row_items(self, row: dict) -> list[QTableWidgetItem]:
        # "label" lets an app show its own word (e.g. INFO, RED) while the colour and the
        # verdict still come from the standard pass / warn / fail status.
        status = str(row.get("status", ""))
        label = str(row.get("label") or status).upper()
        items = []
        for value in (label, str(row.get("item", "")), str(row.get("message", ""))):
            item = QTableWidgetItem(value)
            item.setData(Qt.UserRole, row)
            items.append(item)
        items[0].setForeground(QColor(theme.status_text_colour(status, appearance.is_dark())))
        return items

    def _populate_table(self) -> None:
        self._clear_table()
        rows = self._visible_rows()
        shown = rows[:MAX_ROWS_SHOWN]
        self.table.setRowCount(len(shown))
        for i, row in enumerate(shown):
            for col, item in enumerate(self._create_row_items(row)):
                self.table.setItem(i, col, item)
        self._fit_item_column()
        extra = f" (showing first {MAX_ROWS_SHOWN})" if len(rows) > MAX_ROWS_SHOWN else ""
        self.count_label.setText(f"{len(rows)} rows{extra}")

    def _fit_item_column(self) -> None:
        """Widen Item to fit its longest text (up to ITEM_MAX_WIDTH): the item is what people read."""
        self.table.resizeColumnToContents(1)
        if self.table.columnWidth(1) > ITEM_MAX_WIDTH:
            self.table.setColumnWidth(1, ITEM_MAX_WIDTH)

    def _clear_table(self) -> None:
        self.table.clearContents()
        self.table.setRowCount(0)
        self.details_view.clear()

    # --- Business Logic ---
    def _visible_rows(self) -> list[dict]:
        rows = self._rows
        if self.problems_only_check.isChecked():
            rows = [r for r in rows if r.get("status") != "pass"]
        text = self.filter_input.text().strip().lower()
        if text:
            rows = [r for r in rows if text in " ".join(str(v) for v in r.values()).lower()]
        return rows

    def _on_table_selection_changed(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        row = items[0].data(Qt.UserRole) or {}
        lines = "".join(
            f"<tr><td><b>{html.escape(str(k))}</b></td><td>{html.escape(str(v))}</td></tr>" for k, v in row.items()
        )
        self.details_view.setHtml(f"<table cellpadding='4'>{lines}</table>")
