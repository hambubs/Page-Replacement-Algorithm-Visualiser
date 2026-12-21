"""Test cases and expected outputs for the Page Replacement Algorithm Visualiser.

The assignment's "Testing and Analysis" criterion asks for test inputs and
expected outputs.  This file implements them as pytest assertions against the
bundled ``samples/expected_faults.csv`` authority, plus a handful of hand-traced
checks on the textbook workload.

Run with::

    python -m pytest -q
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from prv.engine import run
from prv.validation import parse_frames, parse_reference

REPO = Path(__file__).resolve().parents[1]
ALGORITHMS = ("FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock")

WORKLOADS: dict[str, tuple[tuple[int, ...], int]] = {}
with (REPO / "samples" / "workloads.csv").open(newline="", encoding="utf-8-sig") as handle:
    for row in csv.DictReader(handle):
        WORKLOADS[row["name"]] = (
            parse_reference(row["reference"]),
            parse_frames(row["frames"]),
        )

EXPECTED: dict[tuple[str, str], int] = {}
with (REPO / "samples" / "expected_faults.csv").open(newline="", encoding="utf-8-sig") as handle:
    for row in csv.DictReader(handle):
        EXPECTED[(row["name"], row["algorithm"])] = int(row["faults"])

SAMPLE = (7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2)
BELADY = (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5)


def _faults(workload: str, algorithm: str) -> int:
    reference, frames = WORKLOADS[workload]
    return run(reference, frames, algorithm).faults


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_engine_matches_expected_faults_for_every_workload(algorithm):
    """For each bundled workload, every algorithm reports the expected count."""
    failures = [
        f"{name}/{algorithm}: engine {_faults(name, algorithm)} "
        f"!= expected {EXPECTED[(name, algorithm)]}"
        for name in WORKLOADS
        if _faults(name, algorithm) != EXPECTED[(name, algorithm)]
    ]
    assert not failures, "; ".join(failures)


@pytest.mark.parametrize(
    "algorithm,expected",
    [("FIFO", 10), ("LRU", 9), ("Optimal", 7)],
)
def test_textbook_workload_three_frames(algorithm, expected):
    """Hand-traced textbook counts: 7 0 1 2 0 3 0 4 2 3 0 3 2 with 3 frames."""
    result = run(SAMPLE, 3, algorithm)
    assert result.references == 13
    assert result.faults == expected
    assert result.hits == 13 - expected
    assert result.faults + result.hits == result.references


def test_fifo_evicts_page_seven_on_step_four():
    """Step 4 loads page 2 into a full frame; FIFO evicts the oldest, page 7."""
    result = run(SAMPLE, 3, "FIFO")
    step4 = result.steps[3]
    assert step4.page == 2
    assert not step4.hit
    assert step4.evicted == 7
    assert step4.frames == (2, 0, 1)


def test_optimal_breaks_never_used_ties_by_lowest_page():
    """At step 4 the residents 7, 1 and 0 are all tied as never used again;
    the policy must evict 1 (the lowest page number among 7 and 1)."""
    result = run(SAMPLE, 3, "Optimal")
    assert result.steps[3].evicted == 1
    assert result.steps[5].evicted == 7
    assert result.faults == 7


def test_belady_anomaly_fifo_faults_rise_with_more_frames():
    """FIFO is not a stack algorithm: belady @ 4 frames faults more than @ 3."""
    assert _faults("belady3", "FIFO") == 9
    assert _faults("belady4", "FIFO") == 10


def test_optimal_is_never_worse_than_any_other_policy_on_every_workload():
    """General optimality is Belady's theorem; this checks it on the bundled set."""
    for name, (reference, frames) in WORKLOADS.items():
        optimal = run(reference, frames, "Optimal").faults
        for algorithm in ALGORITHMS:
            other = run(reference, frames, algorithm).faults
            assert other >= optimal, (
                f"{name}/{algorithm}: {other} faults < Optimal's {optimal}"
            )


def test_repeated_pages_hit_after_the_first():
    """All references after the first to the same page are hits."""
    result = run((5, 5, 5, 5), 2, "FIFO")
    assert result.steps[0].fault
    assert all(step.hit for step in result.steps[1:])
    assert result.faults == 1
