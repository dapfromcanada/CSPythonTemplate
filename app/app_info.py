"""Who this app is. Claude fills this in on the first run (name, description, team)."""

NAME = "CSPythonTemplate"            # no spaces: used for folders like E:\_CSPythonTemplate
DISPLAY_NAME = "CS Python Template"  # shown in the window title and reports
VERSION = "0.1.0"
DESCRIPTION = "Starter app. Replace this with one line saying what the app does."
TEAM = "cs"                          # which department pack this app uses
PROTOTYPE = True                     # True until the app passes the release gate
MAIN_COMMAND = "check-folder"        # what the Run button does
INPUT_KIND = "folder"                # "folder" or "file"
AUTO_RUN = False                     # True = run as soon as every input is chosen (only for quick checks)
