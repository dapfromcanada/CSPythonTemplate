"""Quick check that the window builds and the base shell behaves (no screen needed)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from base.command import run  # noqa: E402
from base.gui import appearance  # noqa: E402
from base.gui.shell import APP_HELP, BUILD_HELP, MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_menu_bar_is_file_settings_help(qapp):
    window = MainWindow()
    names = [a.text().replace("&", "") for a in window.menuBar().actions()]
    assert names == ["File", "Settings", "Help"]
    window.close()


def test_one_input_row_per_file_option(qapp, monkeypatch):
    from base import appinfo

    monkeypatch.setattr(appinfo, "MAIN_COMMAND", "compare-demo")
    window = MainWindow()
    assert [r.option.name for r in window.input_rows] == ["file-a", "file-b"]
    window.close()


def test_light_and_dark_switch(qapp):
    from PySide6.QtGui import QPalette

    window = MainWindow()
    for mode in ("dark", "light", "system"):
        window.change_theme(mode)
        assert appearance.current_mode() == mode
        background = qapp.palette().color(QPalette.Window).lightness()
        if mode == "light":
            assert background > 200, "Light mode must look light even when Windows is dark"
        if mode == "dark":
            assert background < 80, "Dark mode must look dark"
    window.close()


def _wait_for(qapp, condition, seconds=5):
    import time

    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_results_show_in_window(qapp, demo_folder):
    window = MainWindow()
    window.show_answer(run("check-demo", input_folder=str(demo_folder)))
    assert "PROBLEM FOUND" in window.verdict_label.text()
    window.close()


def test_results_view_lists_rows(qapp, demo_folder):
    """The plain results table (used by apps whose results are not files)."""
    from base.gui.results_view import ResultsView

    view = ResultsView()
    view.show_answer(run("check-demo", input_folder=str(demo_folder)))
    assert view.table.rowCount() == 3
    view.problems_only_check.setChecked(True)
    assert view.table.rowCount() == 2  # the warn and the fail
    view.close()


def test_results_view_shows_label_and_room_for_long_items(qapp):
    from base.gui.results_view import ResultsView

    long_item = "configurations/LCMSConfiguration/AcquisitionResolution2_mm"
    view = ResultsView()
    view.show_answer({"results": [{"status": "pass", "label": "info", "item": long_item, "message": "4 → 5"}]})
    assert view.table.item(0, 0).text() == "INFO"
    assert view.table.columnWidth(1) > 250, "the Item column cuts off long setting names"
    view.close()


def test_files_view_shows_folder_then_statuses(qapp, tmp_path):
    """The Explorer-style panel, built on its own so it works whatever panel the app uses."""
    from base.gui.files_view import FilesView, StatusFileModel

    tmp_path = tmp_path / "data"  # keep away from the test's own settings folder
    tmp_path.mkdir()

    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "empty.dat").write_text("")
    (tmp_path / "a.txt").write_text("x")
    panel = FilesView()
    panel.set_input(str(tmp_path))
    model, view = panel.model, panel.view
    assert _wait_for(qapp, lambda: model.rowCount(view.rootIndex()) == 2), "folder contents did not load"

    def status_of(path):
        return model.data(model.index(str(path)).siblingAtColumn(StatusFileModel.STATUS))

    assert status_of(tmp_path / "a.txt") == "–"  # before Run: no status yet
    panel.show_answer(run("check-demo", input_folder=str(tmp_path)))
    assert status_of(tmp_path / "a.txt") == "PASS"
    assert status_of(tmp_path / "sub") == "FAIL"  # folder shows the worst inside
    panel.show_folder(tmp_path / "sub")
    assert _wait_for(qapp, lambda: model.rowCount(view.rootIndex()) == 1)
    assert status_of(tmp_path / "sub" / "empty.dat") == "FAIL"
    assert panel.problems_table.rowCount() == 1  # the Problems list
    panel.close()


def test_help_page_exists():
    assert APP_HELP.exists() or BUILD_HELP.exists()


def test_help_opens_in_its_own_window(qapp):
    window = MainWindow()
    window.open_help("safety")
    help_window = window._help_window
    assert help_window.isVisible() and not help_window.isModal()
    assert "How to build" in help_window.view.toPlainText()
    window.change_theme("dark")  # help redraws with dark colours
    assert "How to build" in help_window.view.toPlainText()
    help_window.close()
    window.close()


def test_status_bar_shows_step_progress_and_stall(qapp):
    import time

    window = MainWindow()
    now = time.monotonic()
    window._run = {"started": now - 130, "last_update": now, "done": 12_400, "total": 80_000,
                   "item": "img_12400.jpg", "step": "Checking images"}
    window._on_tick_timer_timeout()
    assert "12,400 of 80,000" in window.step_label.text() and "img_12400.jpg" in window.step_label.text()
    assert "2:10" in window.elapsed_label.text() and "left" in window.elapsed_label.text()
    window._run["last_update"] = now - 45
    window._on_tick_timer_timeout()
    assert "Still working — no update for 45 s" in window.step_label.text()
    window.close()


def test_error_dialog_copies_everything(qapp):
    from base.gui.error_dialog import ErrorDialog

    dialog = ErrorDialog("Report not saved", "Drive E: is full", "details here", "export-report")
    dialog._on_copy_button_clicked()
    copied = qapp.clipboard().text()
    assert "Drive E: is full" in copied and "export-report" in copied and "Log:" in copied
    dialog.close()


def test_settings_menu_has_export_import_reset(qapp):
    window = MainWindow()
    names = [a.text() for a in window.settings_menu.actions()]
    for wanted in ("Export settings...", "Import settings...", "Reset rules to built-in"):
        assert wanted in names
    window.close()


def test_window_has_the_app_icon(qapp):
    window = MainWindow()
    assert not window.windowIcon().isNull()
    window.close()


# ---------------------------------------------------------------- two-input apps (A / B compares)

@pytest.fixture
def two_files(tmp_path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one\n", encoding="utf-8")
    b.write_text("two\n", encoding="utf-8")
    return str(a), str(b)


@pytest.fixture
def compare_window(qapp, monkeypatch):
    from base import appinfo

    monkeypatch.setattr(appinfo, "MAIN_COMMAND", "compare-demo")
    window = MainWindow()
    yield window
    window.close()


class _FakeDrop:
    """Just enough of a QDropEvent for dropEvent: the dropped file paths."""

    def __init__(self, paths):
        from PySide6.QtCore import QMimeData, QUrl

        self._mime = QMimeData()
        self._mime.setUrls([QUrl.fromLocalFile(p) for p in paths])

    def mimeData(self):  # noqa: N802 (Qt name)
        return self._mime


def test_swap_exchanges_the_two_inputs(compare_window, two_files):
    a, b = two_files
    compare_window.set_input(a, 0)
    compare_window.set_input(b, 1)
    assert not compare_window.swap_button.isHidden()
    compare_window.swap_button.click()
    assert [r.path() for r in compare_window.input_rows] == [b, a]


def test_dropping_two_files_fills_both_inputs(compare_window, two_files):
    compare_window.dropEvent(_FakeDrop(list(two_files)))
    assert [r.path() for r in compare_window.input_rows] == list(two_files)
    assert "a.txt" in compare_window.status_label.text() and "b.txt" in compare_window.status_label.text()


def test_changing_an_input_clears_the_old_verdict(compare_window, two_files, tmp_path):
    """A green banner must never stay on screen next to a file that was not checked."""
    a, b = two_files
    compare_window.set_input(a, 0)
    compare_window.set_input(b, 1)
    compare_window.show_answer(run("compare-demo", file_a=a, file_b=a))
    assert "ALL GOOD" in compare_window.verdict_label.text()
    other = tmp_path / "c.txt"
    other.write_text("three\n", encoding="utf-8")
    compare_window.set_input(str(other), 1)
    assert "ALL GOOD" not in compare_window.verdict_label.text()
    assert "Input changed" in compare_window.verdict_label.text()


def test_auto_run_starts_when_every_input_is_chosen(qapp, monkeypatch, two_files):
    from base import appinfo

    monkeypatch.setattr(appinfo, "MAIN_COMMAND", "compare-demo")
    monkeypatch.setattr(appinfo, "AUTO_RUN", True)
    window = MainWindow()
    window.set_input(two_files[0], 0)
    qapp.processEvents()
    assert window._thread is None, "must not run with only one of two inputs chosen"
    window.set_input(two_files[1], 1)
    assert _wait_for(qapp, lambda: "NEEDS A LOOK" in window.verdict_label.text()), window.verdict_label.text()
    assert _wait_for(qapp, lambda: not window._thread.isRunning())
    window.close()


def test_run_with_an_empty_input_is_refused(compare_window, two_files, monkeypatch):
    shown = []
    monkeypatch.setattr("base.gui.shell.show_error", lambda *a, **k: shown.append(a[1]))
    compare_window.set_input(two_files[0], 0)  # second input left empty
    compare_window.run_button.click()
    assert shown == ["Choose the input"] and compare_window._thread is None
