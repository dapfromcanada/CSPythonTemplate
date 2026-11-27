"""Runs every example in samples/ automatically (see base/selftest.py).

A domain expert adds a test by adding files, not code:
    samples/<command>/<example-name>/  input files + expected.json
The packaged app runs the same check with `<App>.exe selftest`.
"""

from pathlib import Path

import pytest

from base.selftest import check_example, example_name, find_examples

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
EXAMPLES = find_examples(SAMPLES)


def test_there_are_examples():
    assert EXAMPLES, "samples/ has no examples yet. Add at least one."


@pytest.mark.parametrize("expected_file", EXAMPLES, ids=[example_name(p) for p in EXAMPLES])
def test_example(expected_file: Path):
    result = check_example(expected_file)
    assert result.ok, result.problem
