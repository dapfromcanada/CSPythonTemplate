"""Folder picker that shows the files inside each folder, so you can see you are in the right place.

Why not the Windows "Select folder" box: it hides every file, so a folder full of data looks
empty. Qt's own picker shows the files greyed out (they can't be chosen) next to the folders.
"""

from PySide6.QtCore import QDir, QStandardPaths, QUrl
from PySide6.QtWidgets import QFileDialog, QHeaderView, QSplitter, QTreeView, QWidget

DIALOG_SIZE = (900, 540)
SIDEBAR_WIDTH = 190  # wide enough for "SW (F:)" style drive names


def make_folder_dialog(parent: QWidget | None, title: str, start: str = "") -> QFileDialog:
    """Build the picker: choose a folder, but list the files in it too."""
    dialog = QFileDialog(parent, title, start)
    dialog.setFileMode(QFileDialog.FileMode.Directory)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)  # the native one hides files
    dialog.setOption(QFileDialog.Option.ShowDirsOnly, False)
    dialog.setViewMode(QFileDialog.ViewMode.Detail)  # size and date help spot the right folder
    dialog.resize(*DIALOG_SIZE)
    dialog.setSidebarUrls(_places())
    for splitter in dialog.findChildren(QSplitter):
        splitter.setSizes([SIDEBAR_WIDTH, DIALOG_SIZE[0] - SIDEBAR_WIDTH])
    for view in dialog.findChildren(QTreeView):  # give the Name column the room, not the others
        view.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            view.header().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
    return dialog


def _places() -> list[QUrl]:
    """Left-hand shortcuts: Desktop, Documents, home, then every drive (C:, E:, F: ...)."""
    places = [QStandardPaths.writableLocation(loc) for loc in (
        QStandardPaths.StandardLocation.DesktopLocation,
        QStandardPaths.StandardLocation.DocumentsLocation,
        QStandardPaths.StandardLocation.HomeLocation,
    )]
    places += [drive.absolutePath() for drive in QDir.drives()]
    return [QUrl.fromLocalFile(p) for p in places if p]


def choose_folder(parent: QWidget | None, title: str, start: str = "") -> str:
    """Show the picker and return the chosen folder, or "" if cancelled."""
    dialog = make_folder_dialog(parent, title, start)
    if dialog.exec() and dialog.selectedFiles():
        return dialog.selectedFiles()[0]
    return ""
