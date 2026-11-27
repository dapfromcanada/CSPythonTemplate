# CS Python Template

Starting point for customer support (CS) apps. Domain experts build their app here
with Claude; the programmer reviews it at the release gate.

**To start a new app:** open Claude Code and say
"Make me a new app from <this GitHub address>. Call it <name>."
Claude does the rest. CLAUDE.md has the rules it follows.

**To run the app:** double-click `launch.bat` (or the desktop shortcut).

Where things go:
- Results: a `_<AppName>` folder next to the data you checked.
- Settings and logs: your hidden AppData folder.
- Input data is never changed.

For programmers:
- `RELEASE.md` is the release gate checklist; `build.bat` makes the release zip
  (tests, build, and a selftest of the packaged app).
- `GUI_Coding_Standards.md` is the standard all window code follows.
- `CHANGELOG.md` records every change a user can see.
