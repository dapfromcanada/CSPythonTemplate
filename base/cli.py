"""Command line. Every command is available here, built from the registry.

    <app> commands
    <app> check-folder --input-folder samples/check-folder/basic/input --json
    <app> --version

Exit codes (same as ProjectCompare):
    0 = pass (green)   1 = warn (yellow)   2 = fail (red)   3 = could not run (error)
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from base import BASE_VERSION, appinfo
from base.command import all_commands, run
from base.logs import setup_logging

EXIT_CODES = {"pass": 0, "warn": 1, "fail": 2}
EXIT_ERROR = 3
SHOW_ALL_ROWS = ("commands", "config", "doctor", "selftest")
MAX_PRINTED_PROBLEMS = 20


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=appinfo.NAME, description=appinfo.DESCRIPTION)
    parser.add_argument("--version", action="version",
                        version=f"{appinfo.DISPLAY_NAME} {appinfo.VERSION} (base {BASE_VERSION})")
    sub = parser.add_subparsers(dest="command", metavar="command")
    for name, cmd in sorted(all_commands().items()):
        p = sub.add_parser(name, help=cmd.help, description=cmd.help)
        p.add_argument("--json", action="store_true", help="Print the full JSON answer")
        for opt in cmd.options:
            flag = f"--{opt.name}"
            if opt.kind == "flag":
                p.add_argument(flag, dest=opt.dest, action="store_true", help=opt.help)
            else:
                p.add_argument(flag, dest=opt.dest, type=float if opt.kind == "number" else str,
                               required=opt.required, default=opt.default, help=opt.help)
    return parser


def _print_human(answer: dict) -> None:
    print(f"{answer['status'].upper()}: {answer['summary']}")
    for msg in answer.get("messages", []):
        print(f"  - {msg['text']}")
    show_all = answer.get("command") in SHOW_ALL_ROWS
    rows = answer["results"] if show_all else [r for r in answer.get("results", []) if r.get("status") != "pass"]
    for r in rows if show_all else rows[:MAX_PRINTED_PROBLEMS]:
        print(f"  [{r['status']}] {r.get('item', '')}: {r.get('message', '')}")
    if not show_all and len(rows) > MAX_PRINTED_PROBLEMS:
        print(f"  ... and {len(rows) - MAX_PRINTED_PROBLEMS} more (use --json for all)")


def main(argv: list[str] | None = None) -> int:
    """Run one command from the command line and return its exit code."""
    if sys.stdout is None:  # a windowed (no console) exe has nowhere to print
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = sys.stdout
    for stream in (sys.stdout, sys.stderr):
        # The Windows console uses an old character set (cp1252): printing "→" or "✓"
        # would crash. Replace what it can't show instead of crashing.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    setup_logging()
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return EXIT_ERROR
    cmd = all_commands()[args.command]
    kwargs = {opt.dest: getattr(args, opt.dest) for opt in cmd.options}
    answer = run(args.command, **kwargs)
    if args.json:
        print(json.dumps(answer, indent=2, ensure_ascii=False))
    else:
        _print_human(answer)
    if not answer.get("ok", False):
        return EXIT_ERROR
    return EXIT_CODES[answer["status"]]


if __name__ == "__main__":
    sys.exit(main())
