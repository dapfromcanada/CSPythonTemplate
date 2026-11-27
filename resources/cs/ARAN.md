# ARAN.md — CS team knowledge

> Claude reads this before writing code that touches ARAN files, vehicle data or the
> vehicle database. Keep it in plain words. Nothing Fugro-internal (office servers,
> office folders) goes here, because customers run these apps too.

## Vehicle data layout
_To fill in: day folders (YYYYMMDD), session folders, camera views, laser files, SBG logs._

## Project settings files
_To fill in: what the project XML holds, which settings may legitimately change
(e.g. DMI calibration) and which must never differ._

## SBG INS logs
_To fill in: file names, what eventOutA pulses mean, PC clock offset._

## Calibration store
Calibrations are saved as new dated folders, never overwritten:
`YYYYMMDD[_HHMMSS]_<Type>`. Where the store lives is a setting, not hard-coded.

## Vehicle database
- Microsoft SQL on the vehicle, same for us and for customers.
- Log in with Windows login (no password stored anywhere).
- Apps only read. Use a read-only account or permission where possible.
- _To fill in: link the database documentation Claude already wrote._

## Snippets
Small tested Python helpers live next to this file. Each starts with a version line,
e.g. `# sbg_log.py v1`. When two or three apps need the same helper, it becomes shared
code at release.
