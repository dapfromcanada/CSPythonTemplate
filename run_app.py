"""Entry point for the packaged app (build.bat / PyInstaller) and direct launch.

    <App>.exe                      opens the window
    <App>.exe <command> [options]  runs a command with no window (see base/cli.py)
    <App>.exe selftest --samples-folder <folder> --output-file <file>
                                   proves a release build gives the agreed answers
"""

import sys

from base.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
