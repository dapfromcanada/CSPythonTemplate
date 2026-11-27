"""The middle area of the window. This is the app's own space.

Default: an Explorer-style view of the input folder (FilesView). Results fill in
after Run, and a Problems list sits underneath.

For apps whose results are not files (e.g. comparing settings), use the plain
results table instead:
    from base.gui.results_view import ResultsView
    def make_panel(): return ResultsView()

Any panel must have show_answer(answer); set_input(path) and refresh() are optional.
"""

from base.gui.files_view import FilesView


def make_panel():
    """Build the widget for the middle of the window."""
    return FilesView()
