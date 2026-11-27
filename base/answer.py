"""The one answer shape every command returns (GUI, CLI --json and Claude all read it).

{
  "ok": true,
  "status": "pass" | "warn" | "fail",
  "summary": "one plain sentence",
  "results": [ {"status": ..., "item": ..., "message": ..., ...}, ... ],
  "messages": [ {"level": "warn", "text": "..."} ],
  "app": {"name": ..., "version": ..., "base_version": ...},
  "inputs": ["path", ...],
  "command": "check-folder",
  "generated_at": "2026-11-27T07:55:00",
  "rules": "built-in (3fa2c1d0)"
}

A result row may also carry "label": the app's own word for the row (e.g. INFO, RED),
shown in the window instead of PASS / WARN / FAIL. The status still decides colour and verdict.
"""

from __future__ import annotations

import datetime as _dt

from base import BASE_VERSION, appinfo

STATUSES = ("pass", "warn", "fail")
LEVELS = ("info", "warn", "fail")


def _now() -> str:
    return _dt.datetime.now().replace(microsecond=0).isoformat()


def _rules_in_use() -> str:
    """Which rules produced this answer (traceability). Empty if the app has no rules file."""
    try:
        from base import rules

        return rules.describe()
    except Exception:  # never let a rules problem hide the actual answer
        return "unknown (rules file problem)"


def make_answer(
    status: str,
    summary: str,
    results: list[dict] | None = None,
    messages: list[dict] | None = None,
    inputs: list[str] | None = None,
) -> dict:
    """Build a normal answer. Every result row should have status, item and message."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
    for row in results or []:
        if row.get("status") not in STATUSES:
            raise ValueError(f"every result row needs a status in {STATUSES}: {row!r}")
    for msg in messages or []:
        if msg.get("level") not in LEVELS:
            raise ValueError(f"every message needs a level in {LEVELS}: {msg!r}")
    return {
        "ok": True,
        "status": status,
        "summary": summary,
        "results": list(results or []),
        "messages": list(messages or []),
        "app": {"name": appinfo.NAME, "version": appinfo.VERSION, "base_version": BASE_VERSION},
        "inputs": [str(p) for p in (inputs or [])],
        "command": "",
        "generated_at": _now(),
        "rules": _rules_in_use(),
    }


def error_answer(text: str, inputs: list[str] | None = None) -> dict:
    """Something broke. Plain words, never a crash dump."""
    answer = make_answer("fail", text, inputs=inputs)
    answer["ok"] = False
    answer["messages"] = [{"level": "fail", "text": text}]
    return answer


def worst_status(statuses) -> str:
    """fail beats warn beats pass."""
    statuses = list(statuses)
    if "fail" in statuses:
        return "fail"
    if "warn" in statuses:
        return "warn"
    return "pass"
