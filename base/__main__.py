"""Start the app.  No arguments = open the window.  With arguments = command line."""

import sys


def main() -> int:
    """Window when there are no arguments, otherwise the command line."""
    if len(sys.argv) > 1:
        from base.cli import main as cli_main

        return cli_main(sys.argv[1:])
    from base.gui.shell import run_gui

    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
