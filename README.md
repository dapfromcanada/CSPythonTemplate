# CS Python Template

Starting point for customer support (CS) apps. A domain expert builds a working **beta**
here with Claude. The beta is the spec: the programmer and their Claude harden it for release.

**To start a new app:** use the new-app skill in Claude (it asks where and what name, then
clones this template), then open the new folder in Claude Code. CLAUDE.md has the rules
Claude follows from there.

**To run the app:** double-click `launch.bat` (or the desktop shortcut).

Where things go:
- Results: a `_<AppName>` folder next to the data you checked.
- Settings and logs: your hidden AppData folder.
- Input data is never changed.

For programmers:
- `SPEC.md`, `app/rules.yaml` and `samples/` are the spec; `RELEASE.md` is the hardening checklist.
- `GUI_Coding_Standards.md` is the standard all window code follows.
