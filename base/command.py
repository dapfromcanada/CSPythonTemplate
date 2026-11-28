"""Command bus. Every action the app can do is one named command.

The same name is used by the GUI, the CLI and Claude:
    GUI:  the Run button calls run("check-folder", input_folder=...)
    CLI:  <app> check-folder --input-folder E:\\20261028 --json

Naming rules (shared contract):
    - verb first, then noun:   check-calibration, export-report
    - lowercase with dashes
    - core verbs keep the same meaning in every app (CORE_VERBS below)
    - apps may add a new verb only when no core verb fits (it is reviewed at release)
    - reserved base names cannot be used by apps

This module never imports Qt: commands run headless (CLI, tests, packaged self-test).
"""

from __future__ import annotations

import inspect
import logging
import re
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field

from base.answer import error_answer

log = logging.getLogger(__name__)

CORE_VERBS = {
    "check": "Look for problems, report pass / warn / fail",
    "compare": "Show differences between two things",
    "list": "Show items",
    "show": "Show details of one item",
    "export": "Write a file (report, CSV, PDF)",
    "convert": "Turn one file format into another",
    "calculate": "Compute values from inputs",
}

RESERVED = {
    "version", "update", "doctor", "commands", "config", "mcp", "help", "selftest",
    "export-report", "export-help", "check-help",
}

#: Option kinds. folder / file / path are inputs the GUI shows as an input row.
PATH_KINDS = ("folder", "file", "path")
KINDS = PATH_KINDS + ("text", "number", "flag")

_NAME_RE = re.compile(r"^[a-z]+(-[a-z0-9]+)+$")


@dataclass
class Option:
    """One input to a command. name uses dashes: 'input-folder'.

    kind: folder | file | path (either) | text | number | flag
    """

    name: str
    help: str
    kind: str = "path"
    required: bool = True
    default: object = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"option '{self.name}': kind must be one of {KINDS}")

    @property
    def dest(self) -> str:
        return self.name.replace("-", "_")

    @property
    def is_input(self) -> bool:
        return self.kind in PATH_KINDS

    @property
    def label(self) -> str:
        """'input-folder' -> 'Input folder' for the GUI."""
        return self.name.replace("-", " ").capitalize()


@dataclass
class Command:
    """A registered command: name, help, function and options."""
    name: str
    help: str
    func: Callable[..., dict]
    options: list[Option] = field(default_factory=list)
    base: bool = False

    @property
    def inputs(self) -> list[Option]:
        return [o for o in self.options if o.is_input]


@dataclass
class RunContext:
    """Passed to commands that accept a `ctx` argument: progress, status text and Cancel.

    A long command calls ctx.progress(done, total, item) as it goes and stops when
    ctx.cancelled() is True. Updates are throttled so 80,000 images don't slow the run,
    and a line is written to the log every LOG_EVERY_S seconds so a long run leaves a trail.
    """

    on_progress: Callable[[int, int, str], None] = lambda done, total, item: None
    on_status: Callable[[str], None] = lambda text: None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    min_interval_s: float = 0.25  # at most 4 screen updates a second
    _last_update: float = field(default=0.0, repr=False)
    _last_log: float = field(default=0.0, repr=False)

    LOG_EVERY_S = 30.0

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def status(self, text: str) -> None:
        """Say what step is running, e.g. "Reading SBG log". Shown in the status bar."""
        log.info("step: %s", text)
        self.on_status(text)

    def progress(self, done: int, total: int, item: str = "") -> None:
        """Report progress. Cheap to call for every item: it only passes some updates on."""
        now = time.monotonic()
        if now - self._last_log >= self.LOG_EVERY_S:
            self._last_log = now
            log.info("progress %s / %s %s", done, total, item)
        if done >= total or now - self._last_update >= self.min_interval_s:
            self._last_update = now
            self.on_progress(done, total, str(item))


_REGISTRY: dict[str, Command] = {}


def name_problems(name: str) -> list[str]:
    """Hard rule breaks for an app command name (empty list = fine)."""
    problems = []
    if name in RESERVED:
        problems.append(f"'{name}' is reserved for the base")
    if not _NAME_RE.match(name):
        problems.append(f"'{name}' must be lowercase verb-noun with dashes, e.g. check-calibration")
    return problems


def is_new_verb(name: str) -> bool:
    """True when the verb is not on the core list (allowed, but reviewed at release)."""
    return name.split("-")[0] not in CORE_VERBS


def register(cmd: Command) -> None:
    """Add a command to the registry, refusing bad or duplicate names."""
    if not cmd.base:
        problems = name_problems(cmd.name)
        if problems:
            raise ValueError("; ".join(problems))
    if cmd.name in _REGISTRY:
        raise ValueError(f"command '{cmd.name}' is defined twice")
    _REGISTRY[cmd.name] = cmd


def command(name: str, help: str, options=(), base: bool = False):  # noqa: A002 - "help" reads best here
    """Decorator that registers a function as a command."""

    def deco(func):
        register(Command(name=name, help=help, func=func, options=list(options), base=base))
        return func

    return deco


def all_commands() -> dict[str, Command]:
    """Every registered command (base and app), by name."""
    load_all()
    return dict(_REGISTRY)


def get(name: str) -> Command:
    """One command by name; KeyError if there is none."""
    load_all()
    if name not in _REGISTRY:
        raise KeyError(f"no command called '{name}'")
    return _REGISTRY[name]


_loaded = False


def load_all() -> None:
    """Import base and app commands once so they register themselves."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    import app.commands  # noqa: F401
    import base.base_commands  # noqa: F401


def _plain(value: object) -> object:
    """Keep JSON-friendly values as they are; anything else (a Path) as text."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return str(value)


def settings_snapshot(cmd: Command, kwargs: dict) -> dict:
    """The settings a run uses, taken BEFORE it starts, so a report always shows what the
    check really used, even if someone edits the rules afterwards.

    rules:   the command's own section of app/rules.yaml (the whole file if it has no
             section of its own; empty if the app has no rules yet)
    choices: every option that is not an input file or folder, with the value used
    """
    try:
        from base import rules

        data = rules.builtin()
        section = data.get(cmd.name)
        used = {cmd.name: section} if isinstance(section, dict) else data
    except Exception as exc:  # a rules problem must never stop the run itself
        used = {"problem": f"could not read the rules: {exc}"}
    choices = {o.name: kwargs.get(o.dest, o.default) for o in cmd.options if not o.is_input}
    return {"rules": _plain(used), "choices": _plain(choices)}


def run(name: str, ctx: RunContext | None = None, **kwargs) -> dict:
    """Run a command by name and always return an answer, never raise.

    Every run is logged: what was asked, how long it took and what came out,
    so a log shows exactly what happened when someone reports a problem.
    """
    load_all()
    try:
        cmd = get(name)
    except KeyError as exc:
        log.warning("unknown command %r", name)
        return error_answer(str(exc).strip("'\""))
    inputs = [str(kwargs[o.dest]) for o in cmd.inputs if kwargs.get(o.dest)]
    shown = {k: v for k, v in kwargs.items() if k != "ctx"}
    log.info("start %s %s", name, shown)
    started = time.monotonic()
    settings = settings_snapshot(cmd, kwargs)
    try:
        if "ctx" in inspect.signature(cmd.func).parameters:
            kwargs["ctx"] = ctx or RunContext()
        answer = cmd.func(**kwargs)
    except Exception as exc:  # plain words for the user, full detail in the log
        log.error("command %s failed after %.1f s: %s", name, time.monotonic() - started, traceback.format_exc())
        return error_answer(f"{name} stopped with an error: {exc}", inputs)
    answer["command"] = name
    if answer.get("ok"):
        answer["settings"] = settings
    problems = sum(1 for r in answer.get("results", []) if r.get("status") != "pass")
    log.info("finished %s: %s in %.1f s, %d rows, %d problems - %s", name, answer.get("status"),
             time.monotonic() - started, len(answer.get("results", [])), problems, answer.get("summary"))
    if not cmd.base:
        from base import storage

        storage.save_last_answer(answer)
    return answer
