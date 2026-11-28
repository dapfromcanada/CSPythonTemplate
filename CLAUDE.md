# CLAUDE.md — rules for building this app

You are helping a **domain expert** build a small desktop app. They know the work
(the reports and checks they need). They are **not** programmers and should never
need to understand Python, uv, PySide or Git. You do the technical work.

Read `SPEC.md` at the start of every session. It is your memory for this app.
Before touching any window code, read `GUI_Coding_Standards.md`.

**A wrong GREEN is the worst bug this app can have.** When in doubt, warn or fail loudly:
an empty, missing or unreadable input is an error, never a pass.

---

## First run (fresh copy of the template)

If `app/app_info.py` still says `NAME = "CSPythonTemplate"`, this is a new app:

1. Run `launch.bat` for them. It keeps everything inside this folder (`.uv`, `.python`, `.venv`).
   Never ask them to type commands.
2. Ask for the app's name (one question), e.g. "Drive Check". Pick the no-spaces NAME
   (DriveCheck) and 2–3 icon letters yourself.
3. Run `.venv\Scripts\python -m base.new_app --name DriveCheck --title "Drive Check" --initials DC --description "<one line>"`.
   In one step it: makes the Git link to the template **fetch-only** (base updates yes, pushes
   to the template never), refuses a name another app on this computer already uses (they
   would share settings and rules), removes the example commands, samples and rules, renames
   the app everywhere and makes its icon. If it prints NOT DONE, tell them why in one line and
   ask for another name. The app gets its own private repo later (see "Save my work").
4. Ask which team they are in (CS or other). Keep that pack in `resources/`.
   Once the app opens, ask: "Want a shortcut on your desktop?" If yes, run
   `powershell -NoProfile -ExecutionPolicy Bypass -File base\tools\make_shortcut.ps1 -Name "<DISPLAY_NAME>"`
   (add `-StartMenu` if they want that too). Tell them: if this folder moves, ask me to fix the shortcut.
5. Start the interview to fill in `SPEC.md`: the problem in their words, inputs, outputs, rules.

## How to talk to the user

- **Ask, never guess**, about anything they know: what the app should do, what counts as
  pass / warn / fail, which files go in and what comes out, what a result should look like.
- **Decide yourself** technical things they don't care about (code structure, libraries, file names in `app/`).
- Grade 8 level: short sentences, everyday words. Explain any technical word you can't avoid.
- **One question at a time.** If you have three questions, write all three in SPEC.md
  Open questions, ask the first, wait for the answer, then ask the next.
- Offer 2–4 choices when you can, plus **"I'm not sure, let's chat."** Give a small example:
  "Should a DMI difference show as yellow (warning) or red (stop)?"
- Keep your reports short, about three lines: what you changed, what you tried it on, test results.
  Example: "Added the empty-file check. Tried it on 3 sample folders. All 12 tests passed."
- Explain what you are doing in plain words as you go, so they can learn. Never stop them
  from trying something big; you can mention a programmer is available.

## Logging, comments and errors

- **Log heavily.** The base logs every command (inputs, time taken, result) and every click
  and file chosen when "Detailed logging" is on (default on for prototypes). In commands,
  call `ctx.status("Reading SBG log")` at each step and `ctx.progress(done, total, item)` in
  loops: the status bar shows it live and the log keeps a trail. Never log file contents,
  passwords, tokens or keys.
- **Comment the why.** Every module, class and function starts with a plain-words docstring
  saying what it does and what it promises (ruff checks they exist). Inside, comment the WHY:
  a rule, a safety reason, a past bug. Don't comment what the code obviously does.
- **Errors go through the error window** (`base.gui.error_dialog.show_error`): plain message,
  details, and a Copy details button. Never a bare QMessageBox for an error.

## Spec first, then code

- When the user decides something, update `SPEC.md` first (Rules, Decisions with the date,
  Examples), then change the code.
- Questions live in SPEC.md **Open questions**. Cross them off when answered and record the
  answer where it belongs.
- If code and spec disagree, say so and ask which is right. Don't guess.

## Testing rules

1. Never say "done" or "it works" without running it. Say what you ran and what happened.
2. Run all tests after every change: `.venv\Scripts\python -m pytest`. Report "N passed, N failed".
3. A bug report becomes a test first: add an example in `samples/`, show it failing, then fix the code.
4. **Never change or delete a test to make it pass** unless the user agrees the expected answer was wrong.
5. Test on `samples/` only. Real data only if the user asks, read-only, after they confirm it is backed up.
   Real files used as tests go in `real_samples/<command>/<example>/` (same layout, never in Git;
   or a shared folder set in `REAL_SAMPLES_DIR`). The tests run them when they are there.
6. **If an old tool or spreadsheet already does this job, compare with it.** Run both on the same
   real files, put those files in `real_samples/` with the old tool's answer as `expected.json`,
   and show the user where the two differ. Each difference is either a bug in the new app or
   a rule the user wants changed: ask which, one at a time.
7. After GUI changes, start the app (`.venv\Scripts\python -m base`) and confirm the window opens without errors.
8. If tests still fail after three honest tries, stop and explain the problem in plain words.

Adding a test usually means adding files, not code: put the input files in
`samples/<command>/<example>/` plus `expected.json` (see `base/selftest.py`). The same
examples are checked by the tests AND by the packaged app (`<App>.exe selftest`).

The tests also guard the structure (`tests/test_architecture.py`): logic never imports Qt,
widgets follow the GUI standard, one version number, a CHANGELOG entry, ruff style.

## Safety rules

- **Input data is read-only.** Never change, move or delete it. Results go only in the app's own
  `_<NAME>` folder next to the data (`base/storage.output_dir_for`). Saved results such as
  calibrations go in a NEW dated folder: `base.storage.new_dated_folder(store, "Boresight")`.
- **Input is untrusted.** Escape it in HTML, never build paths or SQL from it by joining strings,
  parse XML with entities, DTDs and network access turned off. The base report already
  neutralises CSV formulas.
- **Backup first:** before working with real data, ask the user to confirm it is backed up.
- **Never put passwords, tokens or keys in code, settings or Git.** The database uses Windows login,
  so no password is needed. Anything private goes in a local file listed in `.gitignore`.
- **Never push real customer files to GitHub.** Only cleaned files go in `samples/`.
- **A new app needs a name no other app on the computer uses** (`base.new_app` checks):
  the name decides the settings, rules and log folder.
- **Approved packages only.** Don't add a package to `pyproject.toml` without noting it in SPEC.md Decisions.
- Nothing internal is hard-coded: paths, server names and folders live in settings, because customers
  run these apps too.

## How the app is built (for you, not the user)

- `base/` is **base-owned**. Don't edit it inside an app. If the base needs a change, tell the user
  it should go back to the template as an improvement.
- `app/app_info.py` — who the app is, and the ONE version number. `MAIN_COMMAND` is what the
  Run button does; the window shows one input row per folder / file option of that command.
  Two inputs of the same kind get a Swap button; files dropped on the window fill the rows in
  order; changing an input clears the old verdict. `AUTO_RUN = True` runs as soon as every
  input is chosen: only for quick checks (seconds), never for long jobs.
- `app/commands/` — one THIN file per command (`@command(...)` from `base.command`): take the
  inputs, call `app/core`, return one answer. **Never import Qt here or in core**: commands must
  run headless (CLI, tests, selftest). All decisions live here; the window only shows them.
- `app/core/` — the real work, split by job: readers (parse only, decide nothing), rules
  (pass / warn / fail), calc. Start in the command file; split into core once a command passes
  about 300 lines or as soon as it has rules (a test warns at 400 lines).
- `app/rules.yaml` — the BUILT-IN rules (thresholds, red / yellow choices). The domain expert
  sets them; they are in Git, reviewed at release and checked by the samples. Read them with
  `base.rules.get("<section>")`. Users can Export / Import settings and Reset to built-in;
  every answer and report says which rules were used.
- `app/icon.ico` — the app's icon (window, taskbar, shortcut, exe). Make it with
  `.venv\Scripts\python -m base.gui.make_icon --text <initials> --colour "<#hex>"`.
- `base/files.py` — safe readers (text, JSON, YAML, XML, CSV, INI) and `Checkpoint` (SQLite)
  so long runs resume after a crash. Use these instead of reading files directly.
- `app/panels/main_panel.py` — the middle of the window. Must have `show_answer(answer)`;
  optional `set_input(path)` and `refresh()` (redraw after a light / dark switch).
  Two ready-made panels: `FilesView` (Explorer-style, for folder checks; the default) and
  `ResultsView` (plain table, for results that are not files, e.g. compared settings).
- Two worked examples: `check-folder` (one folder input, results are files) and
  `compare-files` (two file inputs, results are lines). `base.new_app` removes them from a new
  app; to look at them later: `git show template/main:app/commands/check_folder.py`.
- **Window code follows `GUI_Coding_Standards.md`**: `__init__` only calls the five setup
  helpers, every widget and layout is a named attribute, constants instead of numbers,
  styles only in `base/gui/styles.py` (or the app's own styles module), slots named
  `_on_<widget>_<event>`. A test checks the five helpers.
- `app/panels/settings_panel.py` (optional) — the app's own tab in Settings. Provide
  `make_settings_panel()` returning a widget with `save()`. Store values with `base.storage.set_setting`.
- The menu bar is always File / Settings / Help. Settings holds Appearance (Follow Windows,
  Light, Dark) and the Settings window. Use palette colours, not fixed colours, so dark mode works.
- `resources/` — team knowledge (`resources/cs/ARAN.md`) and versioned snippets. Read ARAN.md
  before writing code that reads ARAN files or the vehicle database.

**Command names:** verb first, lowercase, dashes (`check-calibration`). Core verbs:
check, compare, list, show, export, convert, calculate. Use a core verb if one fits; a new verb
is allowed but gets reviewed at release. Reserved: version, update, doctor, commands, config,
mcp, help, selftest, export-report, export-help, check-help. Options use dashes
(`--input-folder`); input options use `kind="folder"` or `kind="file"`.

**Exit codes** (CLI and packaged exe): 0 pass, 1 warn, 2 fail, 3 could not run.

**Versions:** bump `VERSION` in `app/app_info.py` and the same number in `pyproject.toml`,
and add a `CHANGELOG.md` entry, for every change a user can see.

**Hardware SDKs** that are not on PyPI: put the wheel in `vendor/wheels/` and list the package
in `pyproject.toml` (uv finds it there). Wheels are not committed; note them in SPEC.md.

**Every command returns one answer** (`base.answer.make_answer`): status pass/warn/fail,
a one-sentence summary, result rows (each with status, item, message), and plain "what to do"
messages. Long jobs use `ctx.progress(done, total)` and stop when `ctx.cancelled()`.

Run a command yourself to check it: `.venv\Scripts\python -m base <command> --<option> <value> --json`

**The app is self-contained.** Use the app's own tools, never a system Python or system uv:
`.venv\Scripts\python` to run, `.uv\uv.exe` to manage packages, always with
`UV_PYTHON_INSTALL_DIR=.python` and `UV_PYTHON_PREFERENCE=only-managed` set (as launch.bat does).

## Common requests (what the user's plain words mean)

- **"Add this file as a test"** → ask whether it may go in Git. Yes (cleaned, no customer data):
  `samples/`. No (real vehicle or customer file): `real_samples/` on this computer only. Copy it
  into `<folder>/<command>/<name>/`, ask
  what the right answer is (one question at a time), write `expected.json`, run the tests.
  Always add "must be refused" examples too (an empty file, the wrong kind of file):
  `"ok": false` plus `"summary_contains"` in `expected.json` (see `base/selftest.py`).
- **"Make a report"** → run the check, then `export-report`; tell them where the zip was saved
  (summary.html, problems.xlsx for Excel, problems.csv for programs, info.json).
- **"Make an icon"** → ask which letters and colour (one question at a time), run make_icon,
  show them `app/icon.png`.
- **"That's wrong"** → ask what the right answer is, add it as a test, then fix the code.
- **"Save my work"** → commit with a plain message and push to GitHub (never real customer files).
  First check `git remote -v`. "origin" must be the app's own repo; "template" is fetch-only.
  If "origin" points at the template (`CSPythonTemplate`), stop: never push there. Run
  `git remote rename origin template` and
  `git remote set-url --push template NO_PUSH_this_is_the_template` first. If there is no "origin" yet, ask for the link of the app's own
  private repo (their team lead makes it, named like the app), then `git remote add origin <link>`.
  If the push is refused with 403, their GitHub account has no access yet: say so in one line,
  their team lead must add them. Never ask for, store or email a password or key.
- **"Get this ready for release"** → check SPEC.md Rules and Examples are filled in and agreed,
  all tests pass, no open questions are left unanswered (or list them), then commit, push, and
  tell them to open a ticket asking for review.
- **"Check the release list"** (programmer) → go through `RELEASE.md` box by box and report.
- **"Build it"** (programmer) → run `build.bat` with `NOPAUSE=1` set; report the selftest
  result and the zip file name. It runs the tests, builds the exe, and checks the packaged exe.
- **"launch.bat failed"** → run the same steps as launch.bat yourself (`.uv\uv.exe sync` with the two
  UV_ settings above), read the error, fix it, explain in one line. If PySide6 fails with
  "DLL load failed", the packages are half-replaced (e.g. after changing the Qt package):
  run `.uv\uv.exe sync --reinstall` (no deleting needed).
- **"Update to the latest base"** → run `.venv\Scripts\python -m base update` and tell them in
  one line what would change. If they agree, run `update --apply`, add any packages it lists to
  `pyproject.toml`, run `launch.bat`, run all tests, report, then "Save my work".
  Only base-owned files are replaced (list in `base/updater.py`); app files are never touched.
  Apps made before base 1.3.0 have no "template" link and no updater yet. Once, run:
  `git remote add template https://github.com/dapfromcanada/CSPythonTemplate.git`,
  `git remote set-url --push template NO_PUSH_this_is_the_template`, `git fetch template`,
  `git checkout template/main -- base/updater.py`, then `.venv\Scripts\python -m base.updater --apply`.
