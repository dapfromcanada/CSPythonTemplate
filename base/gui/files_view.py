"""Explorer-style view of the input folder, with results filled in after Run.

  [Up]  E:\\20261028                        [Filter names...]
  Name            Status  Message          Size    Date modified
  sub             FAIL    1 problem(s) inside
  a.txt           PASS    OK               1 KB
  Problems (1)
  FAIL  sub/empty.dat   File is empty      <- click to jump to the file

- Shows folders and files as soon as an input is chosen (before Run).
- Double-click a folder to go in, Up to go back. Files are never opened or changed here.
- A folder's status is the worst status of anything inside it.
- Results whose item is not a file (e.g. a setting) still show in the Problems list.
- Qt loads folders in the background, so big or network folders don't freeze the window.
"""

from __future__ import annotations

import html
import os
from pathlib import Path

from PySide6.QtCore import QDir, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileSystemModel,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from base import theme
from base.answer import worst_status
from base.gui import appearance

MAX_PROBLEMS_SHOWN = 20_000  # the full list is always in the report package
FILTER_WIDTH = 220
NAME_WIDTH = 260
STATUS_WIDTH = 70
MESSAGE_WIDTH = 260
FILES_HEIGHT = 500
PROBLEMS_HEIGHT = 160
LEFT_WIDTH = 760
DETAILS_WIDTH = 260
TYPE_COLUMN = 2  # QFileSystemModel's "Type" column, not needed
PROBLEM_COLUMNS = ["Status", "Item", "Message"]


def _key(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _details_html(info: dict) -> str:
    lines = "".join(f"<tr><td><b>{html.escape(str(k))}</b></td><td>{html.escape(str(v))}</td></tr>"
                    for k, v in info.items())
    return f"<table cellpadding='4'>{lines}</table>"


class StatusFileModel(QFileSystemModel):
    """The normal file model plus two columns: Status and Message (read-only)."""

    STATUS = 4
    MESSAGE = 5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
        self._files: dict[str, dict] = {}
        self._folders: dict[str, tuple[str, int]] = {}  # key -> (worst status, problem count)

    def set_results(self, root: Path | None, rows: list[dict]) -> None:
        self._files, folders = {}, {}
        if root is not None:
            root_key = _key(root)
            for row in rows:
                full = Path(root) / str(row.get("item", ""))
                self._files[_key(full)] = row
                status = row.get("status", "pass")
                parent = full.parent
                while True:
                    k = _key(parent)
                    old_status, old_count = folders.get(k, ("pass", 0))
                    folders[k] = (worst_status([old_status, status]), old_count + (status != "pass"))
                    if k == root_key or parent.parent == parent:
                        break
                    parent = parent.parent
        self._folders = folders
        self.layoutChanged.emit()

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802 (Qt name)
        return 6

    def headerData(self, section, orientation, role=Qt.DisplayRole):  # noqa: N802
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and section in (self.STATUS, self.MESSAGE):
            return "Status" if section == self.STATUS else "Message"
        return super().headerData(section, orientation, role)

    def status_for(self, index: QModelIndex) -> tuple[str, str]:
        key = _key(self.filePath(index))
        if key in self._files:
            row = self._files[key]
            return str(row.get("status", "")), str(row.get("message", ""))
        if key in self._folders:
            status, count = self._folders[key]
            return status, (f"{count} problem(s) inside" if count else "OK")
        return "", ""

    def row_for(self, index: QModelIndex) -> dict | None:
        return self._files.get(_key(self.filePath(index)))

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and index.column() in (self.STATUS, self.MESSAGE):
            status, message = self.status_for(index)
            if role == Qt.DisplayRole:
                return (status.upper() or "–") if index.column() == self.STATUS else message
            if role == Qt.ForegroundRole and index.column() == self.STATUS and status:
                return QColor(theme.status_text_colour(status, appearance.is_dark()))
            return None
        return super().data(index, role)


class FilesView(QWidget):
    """Explorer-style panel: folder contents, statuses after Run, and a Problems list."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self._root: Path | None = None  # the chosen input folder
        self._answer_rows: list[dict] = []
        self.model = StatusFileModel(self)
        self.up_button = QPushButton("Up")
        self.where_label = QLabel("Choose a folder to see its files.")
        self.filter_input = QLineEdit()
        self.view = QTreeView()
        self.problems_label = QLabel("")
        self.problems_table = QTableWidget(0, len(PROBLEM_COLUMNS))
        self.details_view = QTextBrowser()
        self.files_box = QWidget()
        self.problems_box = QWidget()
        self.left_splitter = QSplitter(Qt.Vertical)
        self.main_splitter = QSplitter(Qt.Horizontal)

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.top_layout = QHBoxLayout()
        self.top_layout.addWidget(self.up_button)
        self.top_layout.addWidget(self.where_label, 1)
        self.top_layout.addWidget(self.filter_input)
        self.files_layout = QVBoxLayout(self.files_box)
        self.files_layout.setContentsMargins(0, 0, 0, 0)
        self.files_layout.addLayout(self.top_layout)
        self.files_layout.addWidget(self.view)
        self.problems_layout = QVBoxLayout(self.problems_box)
        self.problems_layout.setContentsMargins(0, 0, 0, 0)
        self.problems_layout.addWidget(self.problems_label)
        self.problems_layout.addWidget(self.problems_table)
        self.left_splitter.addWidget(self.files_box)
        self.left_splitter.addWidget(self.problems_box)
        self.main_splitter.addWidget(self.left_splitter)
        self.main_splitter.addWidget(self.details_view)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.main_splitter)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.up_button.clicked.connect(self._on_up_button_clicked)
        self.filter_input.textChanged.connect(self._on_filter_input_changed)
        self.view.doubleClicked.connect(self._on_view_double_clicked)
        self.problems_table.itemSelectionChanged.connect(self._on_problems_table_selection_changed)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.filter_input.setMaximumWidth(FILTER_WIDTH)
        self.view.setRootIsDecorated(False)
        self.view.setItemsExpandable(False)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.problems_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.problems_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.problems_table.verticalHeader().setVisible(False)
        problems_header = self.problems_table.horizontalHeader()
        problems_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        problems_header.setSectionResizeMode(1, QHeaderView.Interactive)
        problems_header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.left_splitter.setSizes([FILES_HEIGHT, PROBLEMS_HEIGHT])
        self.main_splitter.setSizes([LEFT_WIDTH, DETAILS_WIDTH])

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        self.view.setModel(self.model)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(0, Qt.AscendingOrder)
        self.view.selectionModel().currentRowChanged.connect(self._on_view_current_changed)
        header = self.view.header()
        header.moveSection(header.visualIndex(StatusFileModel.STATUS), 1)
        header.moveSection(header.visualIndex(StatusFileModel.MESSAGE), 2)
        header.setSectionHidden(TYPE_COLUMN, True)
        header.resizeSection(0, NAME_WIDTH)
        header.resizeSection(StatusFileModel.STATUS, STATUS_WIDTH)
        header.resizeSection(StatusFileModel.MESSAGE, MESSAGE_WIDTH)
        header.setSectionResizeMode(QHeaderView.Interactive)
        self.filter_input.setPlaceholderText("Filter names...")
        self.details_view.setPlaceholderText("Select a file to see details.")
        self.problems_table.setHorizontalHeaderLabels(PROBLEM_COLUMNS)
        self.problems_box.setVisible(False)
        self._update_up_button()

    # --- Panel interface ---
    def set_input(self, path: str) -> None:
        """Called by the shell when the user picks or types an input."""
        p = Path(path)
        if not path or not p.exists():
            return
        self._root = p if p.is_dir() else p.parent
        self.model.set_results(None, [])
        self.problems_box.setVisible(False)
        self.show_folder(self._root)
        if p.is_file():
            self.view.setCurrentIndex(self.model.index(str(p)))

    def show_answer(self, answer: dict) -> None:
        self._answer_rows = list(answer.get("results", []))
        inputs = answer.get("inputs", [])
        if inputs and Path(inputs[0]).exists() and _key(self._root or "") != _key(Path(inputs[0])):
            self.set_input(inputs[0])
        self.model.set_results(self._root, self._answer_rows)
        self._populate_problems_table()

    def refresh(self) -> None:
        """Redraw, e.g. after switching light / dark mode."""
        self._populate_problems_table()
        self.view.viewport().update()

    # --- Dynamic rows: factory + populate + clear ---
    def _create_problem_items(self, row: dict) -> list[QTableWidgetItem]:
        status = str(row.get("status", ""))
        items = []
        for value in (status.upper(), str(row.get("item", "")), str(row.get("message", ""))):
            item = QTableWidgetItem(value)
            item.setData(Qt.UserRole, row)
            items.append(item)
        items[0].setForeground(QColor(theme.status_text_colour(status, appearance.is_dark())))
        return items

    def _populate_problems_table(self) -> None:
        self._clear_problems_table()
        if not self._answer_rows:
            return
        problems = [r for r in self._answer_rows if r.get("status") != "pass"]
        shown = problems[:MAX_PROBLEMS_SHOWN]
        self.problems_table.setRowCount(len(shown))
        for i, row in enumerate(shown):
            for col, item in enumerate(self._create_problem_items(row)):
                self.problems_table.setItem(i, col, item)
        self.problems_label.setText(f"Problems ({len(problems)})" if problems else "No problems found.")
        self.problems_box.setVisible(True)

    def _clear_problems_table(self) -> None:
        self.problems_table.clearContents()
        self.problems_table.setRowCount(0)

    # --- Business Logic ---
    def show_folder(self, folder: Path) -> None:
        self.model.setRootPath(str(folder))
        self.view.setRootIndex(self.model.index(str(folder)))
        self.where_label.setText(str(folder))
        self._update_up_button()

    def current_folder(self) -> Path | None:
        index = self.view.rootIndex()
        return Path(self.model.filePath(index)) if index.isValid() else None

    def _update_up_button(self) -> None:
        folder = self.current_folder()
        self.up_button.setEnabled(bool(folder) and folder.parent != folder)

    def _on_up_button_clicked(self) -> None:
        folder = self.current_folder()
        if folder and folder.parent != folder:
            self.show_folder(folder.parent)

    def _on_view_double_clicked(self, index: QModelIndex) -> None:
        if self.model.isDir(index):
            self.show_folder(Path(self.model.filePath(index)))

    def _on_filter_input_changed(self, text: str) -> None:
        text = text.strip()
        self.model.setNameFilterDisables(False)
        self.model.setNameFilters([f"*{text}*"] if text else [])

    def _on_view_current_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            return
        index = current.siblingAtColumn(0)
        info = {"name": self.model.fileName(index), "path": self.model.filePath(index)}
        if not self.model.isDir(index):
            info["size"] = f"{self.model.size(index):,} bytes"
        status, message = self.model.status_for(index)
        if status:
            info["status"] = status.upper()
            info["message"] = message
        for k, v in (self.model.row_for(index) or {}).items():
            info.setdefault(k, v)
        self.details_view.setHtml(_details_html(info))

    def _on_problems_table_selection_changed(self) -> None:
        items = self.problems_table.selectedItems()
        if not items or self._root is None:
            return
        row = items[0].data(Qt.UserRole) or {}
        target = self._root / str(row.get("item", ""))
        if target.exists():
            self.show_folder(target.parent)
            index = self.model.index(str(target))
            self.view.setCurrentIndex(index)
            self.view.scrollTo(index)
        else:  # not a file (e.g. a setting): just show its details
            self.details_view.setHtml(_details_html(row))
