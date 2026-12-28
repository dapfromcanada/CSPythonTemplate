# RELEASE.md — the release gate checklist

The programmer works through this before an app goes to other people or customers.
Claude can check most of it: say **"check the release list"**. Every box must be ticked.

## 1. The spec is complete
- [ ] `SPEC.md` Why we are building it (section 0): the need, business case, approving
      manager and domain expert are filled in.
- [ ] `SPEC.md` Rules (section 6): every fail / warn situation and why.
- [ ] `SPEC.md` Examples (section 7): each one is a folder in `samples/`, agreed by the domain expert.
- [ ] `SPEC.md` Open questions: none left, or each one has an answer.
- [ ] The app does what the spec says (programmer tried it on real data, read-only, after a backup).

## 2. Results are right
- [ ] All tests pass (`.venv\Scripts\python -m pytest`), including the architecture tests.
- [ ] Extra tests for edge cases: empty, broken, huge and odd files (Claude can generate many).
- [ ] An empty or unreadable input is an **error, never a pass**. A wrong GREEN is the worst bug.
- [ ] **Same answer as the old tool**, if there is one: real files in `real_samples/` (never in
      Git) with the old tool's answer as `expected.json`; `pytest` shows them passing.

## 3. Safe
- [ ] Input data is only read. Results go only in `_<AppName>` next to the data, or a new
      dated folder (`storage.new_dated_folder`) for saved results such as calibrations.
- [ ] No passwords, tokens or keys in code, settings or Git.
- [ ] Untrusted input is handled safely: HTML escaped, CSV formulas neutralised (base report
      does this), XML parsed with entities, DTDs and network access turned off.
- [ ] Nothing internal is hard-coded (office paths, server names): these are settings,
      because customers run these apps too.
- [ ] Only approved packages; any `vendor/wheels` SDK is noted in SPEC.md Decisions.

## 4. Ready for users
- [ ] `PROTOTYPE = False` in `app/app_info.py` (detailed logging then defaults to off).
- [ ] `app/rules.yaml` reviewed: every value agreed and explained in SPEC.md section 6.
- [ ] User help written: `resources/help/index.html` (plain HTML, screenshots of the real
      window, sections with ids so F1 can jump to them).
- [ ] Speed is fine on a real full-size data set. If not, note it as a Rust candidate.

## 5. Domain expert sign-off
- [ ] The domain expert ran the release on their own real files and agrees it does the job.
      Their name and the date are in `SPEC.md` Decisions. No sign-off, no release.
- [ ] `SPEC.md` Time log (section 11) has the programmer's hours added.

## 6. Build and hand out
- [ ] Build the release with the programmer's own release tools (the beta has none on purpose).
- [ ] Tag the release in Git: `v<version>`.
- [ ] Tell the domain expert it is released, and that the Python app on GitHub stays
      the living spec for future changes.
