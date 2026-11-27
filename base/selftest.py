"""Runs the examples in samples/ and compares each answer with expected.json.

Used by the test suite (tests/test_samples.py) AND by the packaged app
(`<App>.exe selftest`), so a release build proves it still gives the agreed answers.

    samples/<command>/<example-name>/
        input files...  (cleaned, never real customer data)
        expected.json   {"command", "options", "status", "results": [{"item", "status"}, ...]}

Paths in "options" are relative to the example folder.
Only the keys written in expected.json are compared, so extra columns are fine.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from base.command import get, run


@dataclass
class ExampleResult:
    """Outcome of one sample example."""
    name: str
    ok: bool
    problem: str = ""


def find_examples(samples: Path) -> list[Path]:
    """Every expected.json under samples/<command>/<example>/."""
    return sorted(Path(samples).glob("*/*/expected.json"))


def example_name(expected_file: Path) -> str:
    """Short name of an example, e.g. check-folder/basic."""
    return f"{expected_file.parent.parent.name}/{expected_file.parent.name}"


def check_example(expected_file: Path) -> ExampleResult:
    """Run one example and compare its answer with expected.json."""
    name = example_name(expected_file)
    expected = json.loads(expected_file.read_text(encoding="utf-8"))
    example_dir = expected_file.parent
    cmd = get(expected["command"])
    inputs = {o.name for o in cmd.inputs}
    kwargs = {}
    for option, value in expected.get("options", {}).items():
        if option in inputs:
            value = str(example_dir / value)
        kwargs[option.replace("-", "_")] = value

    answer = run(expected["command"], **kwargs)

    if not answer["ok"]:
        return ExampleResult(name, False, f"could not run: {answer['summary']}")
    if answer["status"] != expected["status"]:
        return ExampleResult(name, False, f"status is {answer['status']}, expected {expected['status']}")
    if "results" in expected:
        got = {r["item"]: r for r in answer["results"]}
        want_items = {r["item"] for r in expected["results"]}
        if set(got) != want_items:
            return ExampleResult(name, False, f"items {sorted(got)} differ from expected {sorted(want_items)}")
        for want in expected["results"]:
            row = got[want["item"]]
            for key, value in want.items():
                if row.get(key) != value:
                    return ExampleResult(name, False, f"{want['item']}: {key} is {row.get(key)!r}, expected {value!r}")
    return ExampleResult(name, True)
