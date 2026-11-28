"""The base shell: the same window frame for every app.

  menu bar      File (open, recent, export report, exit)
                Settings (appearance, settings window, export / import settings, reset rules)
                Help (help F1 in its own window, about, get help)
  input rows    one per folder / file option of the main command (Browse, drag-and-drop)
  Run / Export  the two main buttons
  verdict       big pass / warn / fail banner with the summary and "What to do"
  middle area   the app's own panel (app/panels/main_panel.py)
  status bar    idle:    app, version, input, rules in use, PROTOTYPE
                running: live step, item, count, elapsed time, time left, progress bar, Cancel,
                         and a "Still working — no update for 45 s" warning if a step stalls,
                         so you can always tell slow from stuck.

Follows GUI_Coding_Standards.md. Apps don't edit this file: they add commands
and fill the middle area.
"""

from __future__ import annotations

import sys
import threading
import time
import webbrowser
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QStandardPaths, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QActionGroup, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from base import BASE_VERSION, appinfo, logs, rules, storage, support
from base.command import RunContext, all_commands, run
from base.gui import appearance, styles
from base.gui.error_dialog import install_crash_handler, show_error
from base.gui.input_row import InputRow

ROOT = Path(__file__).resolve().parents[2]
BUILD_HELP = ROOT / "resources" / "common" / "help" / "how_to_build.html"
APP_HELP = ROOT / "resources" / "help" / "index.html"  # written at hardening
APP_ICON = ROOT / "app" / "icon.ico"

DEFAULT_WIDTH = 1100
DEFAULT_HEIGHT = 720
MAX_RECENT = 8
STOP_WAIT_MS = 3000
TICK_MS = 1000  # the clock in the status bar moves every second: proof the app is alive
STALL_S = 30  # no progress for this long -> say so in the status bar
PROGRESS_WIDTH = 160
VERDICT_WORDS = {"pass": "✓ ALL GOOD", "warn": "! NEEDS A LOOK", "fail": "✕ PROBLEM FOUND"}
WAITING_TEXT = "Choose the input and press Run."
STALE_TEXT = "Input changed — press Run to check it. (The result shown before was for the old input.)"


def _exists(path: str) -> bool:
    """True only for a real chosen path. Path("") means "this folder" and would count as chosen."""
    return bool(path) and Path(path).exists()


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class _Worker(QObject):
    """Runs one command off the screen thread so the window never freezes."""

    progress = Signal(int, int, str)
    status = Signal(str)
    finished = Signal(dict)

    def __init__(self, name: str, kwargs: dict):
        super().__init__()
        self.name = name
        self.kwargs = kwargs
        self.cancel_event = threading.Event()

    @Slot()
    def go(self) -> None:
        ctx = RunContext(on_progress=lambda d, t, i: self.progress.emit(d, t, i),
                         on_status=lambda text: self.status.emit(text), cancel_event=self.cancel_event)
        self.finished.emit(run(self.name, ctx=ctx, **self.kwargs))


class MainWindow(QMainWindow):
    """The app window: menus, input rows, verdict, the app's panel and the status bar."""
    def __init__(self):
        super().__init__()
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self) -> None:
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        self._help_window = None
        self._run = {"started": 0.0, "last_update": 0.0, "done": 0, "total": 0, "item": "", "step": ""}
        self.main_command = all_commands().get(appinfo.MAIN_COMMAND)
        self.input_rows: list[InputRow] = []

        # menus
        self.file_menu = self.menuBar().addMenu("&File")
        self.open_action = QAction("Open...", self)
        self.recent_menu = self.file_menu.addMenu("Recent")
        self.export_action = QAction("Export report", self)
        self.exit_action = QAction("Exit", self)
        self.settings_menu = self.menuBar().addMenu("&Settings")
        self.appearance_menu = self.settings_menu.addMenu("Appearance")
        self.appearance_group = QActionGroup(self)
        self.appearance_actions = {key: QAction(words, self, checkable=True)
                                   for key, words in appearance.MODES.items()}
        self.settings_action = QAction("Settings...", self)
        self.export_settings_action = QAction("Export settings...", self)
        self.import_settings_action = QAction("Import settings...", self)
        self.reset_rules_action = QAction("Reset rules to built-in", self)
        self.help_menu = self.menuBar().addMenu("&Help")
        self.help_action = QAction("Help", self)
        self.about_action = QAction("About", self)
        self.get_help_action = QAction("Get help (ticket)...", self)

        # body
        self.body_widget = QWidget()
        self.swap_button = QPushButton("Swap")
        self.run_button = QPushButton("Run")
        self.export_button = QPushButton("Export report")
        self.verdict_label = QLabel(WAITING_TEXT)
        self.todo_label = QLabel("")
        from app.panels.main_panel import make_panel

        self.panel = make_panel()

        # status bar
        self.status_label = QLabel("")
        self.step_label = QLabel("")
        self.elapsed_label = QLabel("")
        self.progress_bar = QProgressBar()
        self.cancel_button = QPushButton("Cancel")
        self.prototype_label = QLabel("PROTOTYPE")
        self.tick_timer = QTimer(self)

    # --- Layout ---
    def _create_layouts(self) -> None:
        self.file_menu.insertAction(self.recent_menu.menuAction(), self.open_action)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.export_action)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.exit_action)
        for action in self.appearance_actions.values():
            self.appearance_group.addAction(action)
            self.appearance_menu.addAction(action)
        self.settings_menu.addSeparator()
        self.settings_menu.addAction(self.settings_action)
        self.settings_menu.addSeparator()
        self.settings_menu.addAction(self.export_settings_action)
        self.settings_menu.addAction(self.import_settings_action)
        self.settings_menu.addAction(self.reset_rules_action)
        self.help_menu.addAction(self.help_action)
        self.help_menu.addAction(self.about_action)
        self.help_menu.addAction(self.get_help_action)

        self.inputs_layout = QVBoxLayout()
        self.button_layout = QHBoxLayout()
        self.button_layout.addStretch(1)
        self.button_layout.addWidget(self.swap_button)
        self.button_layout.addWidget(self.run_button)
        self.button_layout.addWidget(self.export_button)

        self.main_layout = QVBoxLayout(self.body_widget)
        self.main_layout.addLayout(self.inputs_layout)
        self.main_layout.addLayout(self.button_layout)
        self.main_layout.addWidget(self.verdict_label)
        self.main_layout.addWidget(self.todo_label)
        self.main_layout.addWidget(self.panel, 1)
        self.setCentralWidget(self.body_widget)

        self.statusBar().addWidget(self.status_label, 1)
        self.statusBar().addWidget(self.step_label, 1)
        self.statusBar().addPermanentWidget(self.elapsed_label)
        self.statusBar().addPermanentWidget(self.progress_bar)
        self.statusBar().addPermanentWidget(self.cancel_button)
        self.statusBar().addPermanentWidget(self.prototype_label)

    # --- Signals & Slots ---
    def _connect_signals(self) -> None:
        self.open_action.triggered.connect(self._on_open_action_triggered)
        self.export_action.triggered.connect(self._on_export_button_clicked)
        self.exit_action.triggered.connect(self.close)
        for key, action in self.appearance_actions.items():
            action.triggered.connect(lambda _=False, k=key: self._on_appearance_action_triggered(k))
        self.settings_action.triggered.connect(self._on_settings_action_triggered)
        self.export_settings_action.triggered.connect(self._on_export_settings_action_triggered)
        self.import_settings_action.triggered.connect(self._on_import_settings_action_triggered)
        self.reset_rules_action.triggered.connect(self._on_reset_rules_action_triggered)
        self.help_action.triggered.connect(lambda: self.open_help())
        self.about_action.triggered.connect(self._on_about_action_triggered)
        self.get_help_action.triggered.connect(self._on_get_help_action_triggered)
        self.swap_button.clicked.connect(self._on_swap_button_clicked)
        self.run_button.clicked.connect(self._on_run_button_clicked)
        self.export_button.clicked.connect(self._on_export_button_clicked)
        self.cancel_button.clicked.connect(self._on_cancel_button_clicked)
        self.tick_timer.timeout.connect(self._on_tick_timer_timeout)

    # --- Styling ---
    def _apply_styles(self) -> None:
        self.run_button.setObjectName("primary_button")
        self.verdict_label.setObjectName("verdict_label")
        self.prototype_label.setObjectName("prototype_label")
        for widget in (self.run_button, self.verdict_label, self.prototype_label):
            widget.style().unpolish(widget)  # re-read the stylesheet now the name is set
            widget.style().polish(widget)
        self.verdict_label.setStyleSheet(styles.verdict_qss(None))
        self.verdict_label.setWordWrap(True)
        self.todo_label.setWordWrap(True)
        self.progress_bar.setFixedWidth(PROGRESS_WIDTH)
        self.help_action.setShortcut(QKeySequence.HelpContents)  # F1
        self.open_action.setShortcut(QKeySequence.Open)

    # --- Initial State ---
    def _load_initial_state(self) -> None:
        title = f"{appinfo.DISPLAY_NAME} {appinfo.VERSION}"
        self.setWindowTitle(title + ("  —  PROTOTYPE" if appinfo.PROTOTYPE else ""))
        if APP_ICON.exists():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self.prototype_label.setVisible(appinfo.PROTOTYPE)
        self.reset_rules_action.setVisible(rules.BUILTIN_FILE.exists())
        self.setAcceptDrops(True)  # drop one or more files / folders anywhere on the window
        self.tick_timer.setInterval(TICK_MS)
        self._show_running(False)
        self.appearance_actions[appearance.current_mode()].setChecked(True)
        self._populate_input_rows()
        self._populate_recent_menu()
        geometry = storage.get_setting("window_geometry")
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        else:
            self.resize(DEFAULT_WIDTH, DEFAULT_HEIGHT)
        self._update_status()

    # --- Dynamic widgets: input rows ---
    def _create_input_row_widget(self, option) -> InputRow:
        row = InputRow(option)
        row.path_chosen.connect(lambda path, o=option: self._on_input_row_path_chosen(o, path))
        return row

    def _populate_input_rows(self) -> None:
        self._clear_input_rows()
        options = self.main_command.inputs if self.main_command else []
        for option in options:
            row = self._create_input_row_widget(option)
            self.inputs_layout.addWidget(row)
            self.input_rows.append(row)
        for row in self.input_rows:
            last = storage.get_setting(f"last_{row.option.dest}", "")
            if last:
                row.path_input.setText(last)
        if self.input_rows and self.input_rows[0].path():
            self._show_input_in_panel(self.input_rows[0].path())
        # Swap only makes sense for two inputs of the same kind (A / B compares).
        kinds = {r.option.kind for r in self.input_rows}
        self.swap_button.setVisible(len(self.input_rows) == 2 and len(kinds) == 1)
        self.swap_button.setToolTip("Swap the two inputs")

    def _clear_input_rows(self) -> None:
        while self.inputs_layout.count():
            child = self.inputs_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.input_rows = []

    # --- Dynamic widgets: recent menu ---
    def _create_recent_action(self, path: str) -> QAction:
        action = QAction(path, self)
        action.triggered.connect(lambda _=False, p=path: self.set_input(p))
        return action

    def _populate_recent_menu(self) -> None:
        self._clear_recent_menu()
        recent = storage.get_setting("recent", [])
        for path in recent:
            self.recent_menu.addAction(self._create_recent_action(path))
        self.recent_menu.setEnabled(bool(recent))

    def _clear_recent_menu(self) -> None:
        for action in self.recent_menu.actions():
            self.recent_menu.removeAction(action)
            action.deleteLater()

    # --- Business Logic: input ---
    def set_input(self, path: str, row: int = 0) -> None:
        """Set an input row (default: the first) as if the user had picked it."""
        if row < len(self.input_rows):
            self.input_rows[row].set_path(path)

    def _on_open_action_triggered(self) -> None:
        if self.input_rows:
            self.input_rows[0].browse_button.click()

    def _on_input_row_path_chosen(self, option, path: str) -> None:
        logs.action("input %s chosen: %s", option.name, path)
        if _exists(path):
            storage.set_setting(f"last_{option.dest}", path)
            recent = [p for p in storage.get_setting("recent", []) if p != path]
            storage.set_setting("recent", [path] + recent[: MAX_RECENT - 1])
            self._populate_recent_menu()
            if self.input_rows and option is self.input_rows[0].option:
                self._show_input_in_panel(path)
        self._after_inputs_changed()

    def _on_swap_button_clicked(self) -> None:
        logs.action("Swap clicked")
        first, second = self.input_rows
        a, b = first.path(), second.path()
        first.path_input.setText(b)  # set the text directly: one change, not two runs
        second.path_input.setText(a)
        for row in self.input_rows:
            storage.set_setting(f"last_{row.option.dest}", row.path())
        self._show_input_in_panel(first.path())
        self._after_inputs_changed()

    def _after_inputs_changed(self) -> None:
        """Any input changed: the old result no longer applies; maybe run straight away.

        Why clear: a green banner left on screen after choosing a different file looks like
        that file passed. A wrong GREEN is the worst bug, so the old verdict goes.
        """
        self._update_status()
        if self._thread is not None and self._thread.isRunning():
            return
        if self.verdict_label.text() != WAITING_TEXT:
            self.verdict_label.setText(STALE_TEXT)
            self.verdict_label.setStyleSheet(styles.verdict_qss(None))
            self.todo_label.setText("")
            self.panel.show_answer({"results": [], "inputs": []})
        ready = bool(self.input_rows) and all(_exists(r.path()) for r in self.input_rows if r.option.required)
        if appinfo.AUTO_RUN and ready:
            QTimer.singleShot(0, self._on_run_button_clicked)

    def dragEnterEvent(self, event):  # noqa: N802 (Qt name)
        if event.mimeData().hasUrls() and self.input_rows:
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802 (Qt name)
        """Several files dropped: fill the input rows in order. One file: the first empty row."""
        paths = [str(Path(u.toLocalFile())) for u in event.mimeData().urls() if u.toLocalFile()]
        if not paths or not self.input_rows:
            return
        logs.action("dropped on window: %s", paths)
        if len(paths) == 1:
            empty = [r for r in self.input_rows if not r.path()]
            (empty[0] if empty else self.input_rows[0]).set_path(paths[0])
            return
        for row, path in zip(self.input_rows, paths, strict=False):
            row.path_input.setText(path)
            storage.set_setting(f"last_{row.option.dest}", path)
        self._show_input_in_panel(self.input_rows[0].path())
        self._after_inputs_changed()

    def _show_input_in_panel(self, path: str) -> None:
        if Path(path).exists() and hasattr(self.panel, "set_input"):
            self.panel.set_input(path)

    def _update_status(self, output: str = "") -> None:
        """The idle status line: who the app is, what it's looking at, which rules."""
        parts = [f"{appinfo.NAME} {appinfo.VERSION} (base {BASE_VERSION})"]
        chosen = [r.path() for r in self.input_rows if r.path()]
        if len(chosen) == 1:
            parts.append(f"input: {chosen[0]}")
        elif chosen:
            parts.append("inputs: " + "  |  ".join(Path(p).name for p in chosen))
        described = rules.describe()
        if described:
            parts.append(f"rules: {described}")
        if output:
            parts.append(f"output: {output}")
        self.status_label.setText("   ·   ".join(parts))

    # --- Business Logic: running ---
    def _show_running(self, running: bool) -> None:
        self.status_label.setVisible(not running)
        for widget in (self.step_label, self.elapsed_label, self.progress_bar, self.cancel_button):
            widget.setVisible(running)
        self.run_button.setEnabled(not running)

    def _on_run_button_clicked(self) -> None:
        logs.action("Run clicked")
        if self._thread is not None and self._thread.isRunning():
            return  # one run at a time: a second one would replace the running thread
        if not self.main_command:
            show_error(self, "Nothing to run", "This app has no main command yet.")
            return
        missing = [r.option.label for r in self.input_rows if r.option.required and not _exists(r.path())]
        if missing:
            show_error(self, "Choose the input", "Choose something that exists for: " + ", ".join(missing))
            return
        kwargs = {r.option.dest: r.path() for r in self.input_rows if r.path()}
        now = time.monotonic()
        self._run = {"started": now, "last_update": now, "done": 0, "total": 0, "item": "",
                     "step": self.main_command.help.rstrip(".")}
        self.progress_bar.setRange(0, 0)  # busy until the command reports progress
        self.verdict_label.setText("Working...")
        self.verdict_label.setStyleSheet(styles.verdict_qss(None))
        self._show_running(True)
        self._on_tick_timer_timeout()
        self.tick_timer.start()

        self._thread = QThread(self)
        self._worker = _Worker(self.main_command.name, kwargs)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.go)
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.status.connect(self._on_worker_status)
        self._worker.finished.connect(self._on_worker_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _on_cancel_button_clicked(self) -> None:
        logs.action("Cancel clicked")
        if self._worker:
            self._worker.cancel_event.set()
            self._run["step"] = "Cancelling"

    @Slot(int, int, str)
    def _on_worker_progress(self, done: int, total: int, item: str) -> None:
        self._run.update(done=done, total=total, item=item, last_update=time.monotonic())
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(done)
        self._on_tick_timer_timeout()

    @Slot(str)
    def _on_worker_status(self, text: str) -> None:
        self._run.update(step=text, item="", last_update=time.monotonic())
        self._on_tick_timer_timeout()

    def _on_tick_timer_timeout(self) -> None:
        """Every second: step, item, count, elapsed, time left, or a stall warning."""
        r = self._run
        now = time.monotonic()
        elapsed = now - r["started"]
        quiet = now - r["last_update"]
        if quiet >= STALL_S:
            where = f" ({r['item']})" if r["item"] else ""
            text = f"Still working — no update for {int(quiet)} s{where}"
        else:
            text = f"{r['step']}…"
            if r["total"]:
                text += f" {r['done']:,} of {r['total']:,}"
            if r["item"]:
                text += f" — {r['item']}"
        self.step_label.setText(text)
        left = ""
        if r["total"] and r["done"] and elapsed > 2:
            remaining = elapsed / r["done"] * (r["total"] - r["done"])
            left = f" · about {_clock(remaining)} left"
        self.elapsed_label.setText(f"{_clock(elapsed)}{left}")

    @Slot(dict)
    def _on_worker_finished(self, answer: dict) -> None:
        self.tick_timer.stop()
        self._show_running(False)
        self.show_answer(answer)
        self._update_status()

    def show_answer(self, answer: dict) -> None:
        self.verdict_label.setText(f"{VERDICT_WORDS[answer['status']]} — {answer['summary']}")
        self.verdict_label.setStyleSheet(styles.verdict_qss(answer["status"]))
        todo = [m["text"] for m in answer.get("messages", [])]
        self.todo_label.setText(("What to do: " + "  •  ".join(todo)) if todo else "")
        self.panel.show_answer(answer)
        if not answer.get("ok", True):
            show_error(self, "Could not finish", answer["summary"], command=answer.get("command", ""))

    def _on_export_button_clicked(self) -> None:
        logs.action("Export report clicked")
        answer = run("export-report")
        if not answer["ok"] and "next to the data" in answer["summary"]:
            folder = QFileDialog.getExistingDirectory(self, answer["summary"] + "\n\nChoose where to save")
            if not folder:
                return
            answer = run("export-report", output_folder=folder)
        if answer["ok"]:
            path = answer["results"][0]["message"]
            self._update_status(output=str(Path(path).parent))
            QMessageBox.information(self, "Report saved", f"Saved:\n{path}")
        else:
            show_error(self, "Report not saved", answer["summary"], command="export-report")

    # --- Business Logic: settings ---
    def change_theme(self, mode: str) -> None:
        appearance.set_mode(mode)
        self._after_theme_change()

    def _on_appearance_action_triggered(self, mode: str) -> None:
        logs.action("appearance %s", mode)
        self.change_theme(mode)

    def _on_settings_action_triggered(self) -> None:
        from base.gui.settings_dialog import SettingsDialog

        if SettingsDialog(self).exec():
            self._after_theme_change()

    def _after_theme_change(self) -> None:
        self.appearance_actions[appearance.current_mode()].setChecked(True)
        if hasattr(self.panel, "refresh"):
            self.panel.refresh()
        if self._help_window is not None:
            self._help_window.load()

    def _desktop(self) -> str:
        return QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)

    def _on_export_settings_action_triggered(self) -> None:
        default = str(Path(self._desktop()) / f"{appinfo.NAME}_settings.yaml")
        path, _ = QFileDialog.getSaveFileName(self, "Export settings", default, "Settings (*.yaml)")
        if not path:
            return
        try:
            rules.export_settings(path)
        except (OSError, rules.RulesError) as exc:
            show_error(self, "Settings not exported", str(exc))
            return
        logs.action("settings exported to %s", path)
        QMessageBox.information(self, "Settings exported", f"Saved:\n{path}")

    def _on_import_settings_action_triggered(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import settings", self._desktop(), "Settings (*.yaml)")
        if not path:
            return
        try:
            plan = rules.plan_import(path)
        except (OSError, rules.RulesError) as exc:
            show_error(self, "Settings not imported", str(exc))
            return
        lines = [c.describe() for c in plan.changes] or ["No rule changes."]
        warning = (f"\n\nWARNING: {len(plan.loosened)} check(s) become LESS strict. "
                   "Problems could pass unnoticed." if plan.loosened else "")
        answer = QMessageBox.question(
            self, "Import settings",
            f"Import {Path(path).name}?\n\nRule changes:\n" + "\n".join(lines[:20]) + warning,
        )
        if answer != QMessageBox.Yes:
            return
        rules.apply_import(plan)
        logs.action("settings imported from %s (%d rule changes, %d less strict)",
                    path, len(plan.changes), len(plan.loosened))
        appearance.apply()
        self._after_theme_change()
        self._update_status()

    def _on_reset_rules_action_triggered(self) -> None:
        answer = QMessageBox.question(self, "Reset rules", "Go back to the rules that came with the app?")
        if answer == QMessageBox.Yes:
            rules.reset_to_builtin()
            logs.action("rules reset to built-in")
            self._update_status()

    # --- Business Logic: help ---
    def open_help(self, section: str | None = None) -> None:
        """Help in its own window beside the app. section = an id in the page, e.g. "safety"."""
        from base.gui.help_window import HelpWindow

        page = APP_HELP if APP_HELP.exists() else BUILD_HELP
        if self._help_window is None or self._help_window.page != page:
            self._help_window = HelpWindow(page, self)
        self._help_window.show()
        self._help_window.raise_()
        self._help_window.activateWindow()
        self._help_window.show_section(section)

    def _on_about_action_triggered(self) -> None:
        QMessageBox.about(
            self,
            f"About {appinfo.DISPLAY_NAME}",
            f"<b>{appinfo.DISPLAY_NAME}</b> {appinfo.VERSION}"
            f"{' — PROTOTYPE' if appinfo.PROTOTYPE else ''}<br>{appinfo.DESCRIPTION}"
            f"<br><br>Base {BASE_VERSION} · Python {sys.version.split()[0]}"
            f"<br>Rules: {rules.describe() or 'none'}"
            f"<br>Settings and logs: {storage.appdata_dir()}",
        )

    def _on_get_help_action_triggered(self) -> None:
        """Zip the logs + settings to the Desktop for a ticket, then open the ticket system."""
        try:
            package = support.make_help_package(self._desktop())
        except OSError as exc:
            show_error(self, "Help package not made", str(exc))
            return
        logs.action("help package made: %s", package)
        url = storage.get_setting("ticket_url", "")
        if url:
            webbrowser.open(url)
        where = "Attach it to your ticket." if url else "Attach it to a ticket (the ticket link is not set up yet)."
        QMessageBox.information(self, "Get help", f"Saved your logs and settings to:\n{package}\n\n{where}")

    def closeEvent(self, event):  # noqa: N802 (Qt name)
        storage.set_setting("window_geometry", bytes(self.saveGeometry().toBase64()).decode())
        if self._worker:
            self._worker.cancel_event.set()
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(STOP_WAIT_MS)
        super().closeEvent(event)


def _set_windows_taskbar_id() -> None:
    """Without this, Windows shows Python's icon on the taskbar instead of the app's."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"Company.{appinfo.NAME}.{appinfo.VERSION}")
        except (AttributeError, OSError):
            pass


def run_gui() -> int:
    """Start the window. Returns when it closes."""
    logs.setup_logging()
    _set_windows_taskbar_id()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(appinfo.DISPLAY_NAME)
    if APP_ICON.exists():
        app.setWindowIcon(QIcon(str(APP_ICON)))
    install_crash_handler()
    appearance.apply()
    appearance.follow_windows_changes()
    window = MainWindow()
    window.show()
    return app.exec()
