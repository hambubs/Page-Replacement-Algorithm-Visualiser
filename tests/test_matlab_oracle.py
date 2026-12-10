"""Compare the independent MATLAB oracle with the Python simulation engine.

The comparison is UNVERIFIED until MATLAB regenerates
``artifacts/matlab_oracle.csv`` from ``samples/workloads.csv``.  The oracle must
be regenerated with MATLAB after workload or algorithm changes before these
results are meaningful; this test never launches MATLAB itself.

``samples/workloads.csv`` is owned by another agent.  If those shared sample
inputs change, regenerate the oracle before relying on this parity test.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from prv.engine import run
from prv.validation import parse_frames, parse_reference

ROOT = Path(__file__).resolve().parents[1]
ORACLE_PATH = ROOT / "artifacts" / "matlab_oracle.csv"
WORKLOAD_PATH = ROOT / "samples" / "workloads.csv"
ORACLE_ALGORITHMS = ("FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock")


def _rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_matlab_fault_counts_match_python():
    if not ORACLE_PATH.is_file():
        pytest.skip(
            "MATLAB oracle is absent; regenerate artifacts/matlab_oracle.csv "
            "with tools/matlab_oracle.m before running this parity check."
        )

    oracle_rows = _rows(ORACLE_PATH)
    workloads = {row["name"]: row for row in _rows(WORKLOAD_PATH)}
    expected_coverage = {
        (name, algorithm)
        for name in workloads
        for algorithm in ORACLE_ALGORITHMS
    }
    actual_coverage = {(row["name"], row["algorithm"]) for row in oracle_rows}
    assert actual_coverage == expected_coverage
    assert len(oracle_rows) == len(expected_coverage), "duplicate MATLAB oracle rows"

    for oracle_row in oracle_rows:
        algorithm = oracle_row["algorithm"]
        assert algorithm in ORACLE_ALGORITHMS
        workload = workloads[oracle_row["name"]]
        reference = parse_reference(workload["reference"])
        frames = parse_frames(workload["frames"])
        python_faults = run(reference, frames, algorithm).faults
        assert python_faults == int(oracle_row["faults"]), (
            f"{oracle_row['name']} / {algorithm}: "
            f"Python={python_faults}, MATLAB={oracle_row['faults']}"
        )
