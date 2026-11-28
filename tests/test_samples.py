"""Runs every example in samples/ automatically (see base/selftest.py).

A domain expert adds a test by adding files, not code:
    samples/<command>/<example-name>/  input files + expected.json
The packaged app runs the same check with `<App>.exe selftest`.

Real files (from a vehicle, a customer, an old tool's answer) go in real_samples/ instead:
same layout, never in Git (.gitignore), checked here when present. REAL_SAMPLES_DIR can
point at a shared folder of them instead.
"""

import os
from pathlib import Path

import pytest

from base.selftest import check_example, example_name, find_examples

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
EXAMPLES = find_examples(SAMPLES)
REAL_SAMPLES = Path(os.environ.get("REAL_SAMPLES_DIR") or SAMPLES.parent / "real_samples")
REAL_EXAMPLES = find_examples(REAL_SAMPLES) if REAL_SAMPLES.is_dir() else []


def test_there_are_examples():
    assert EXAMPLES, "samples/ has no examples yet. Add at least one."


@pytest.mark.parametrize("expected_file", EXAMPLES, ids=[example_name(p) for p in EXAMPLES])
def test_example(expected_file: Path):
    result = check_example(expected_file)
    assert result.ok, result.problem


@pytest.mark.parametrize("expected_file", REAL_EXAMPLES, ids=[example_name(p) for p in REAL_EXAMPLES])
def test_real_example(expected_file: Path):
    """Real files on this computer only (never in Git). Often: the old tool's answer = the agreed answer."""
    result = check_example(expected_file)
    assert result.ok, result.problem
