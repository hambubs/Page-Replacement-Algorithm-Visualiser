"""Mathematical property tests for the simulation engine.

These are not golden-value tests. Each test asserts a *theorem* that must hold
for every conforming implementation of the policies, over many randomised
workloads with fixed seeds (so failures are reproducible).

Theorems used
-------------
T1  Partition of outcomes: hits + faults == references for every run, and the
    hit and fault ratios are exact Fractions that sum to 1.
T2  Optimal optimality: Belady's optimal policy minimises the number of page
    faults, so for the same workload and frame count
    faults(Optimal) <= faults(P) for every other policy P.
    (Belady, "A study of replacement algorithms for a virtual-storage
    computer", IBM Systems Journal 5(2), 78-101, 1966,
    doi: 10.1147/sj.52.0078.)
T3  LRU stack property: LRU is a stack algorithm, so adding one more frame can
    never increase its page-fault count.
T4  Fault-rate identity: fault_ratio == faults / references and
    hit_ratio == hits / references as exact rationals.
T5  Frame-count independence of the *reference* string: the trace length
    always equals the number of references, whatever the policy.
"""

from __future__ import annotations

import itertools
import random
from fractions import Fraction

import pytest

from prv.algorithms import ALGORITHMS
from prv.engine import compare, run

SEEDS = range(30)
MAX_PAGES = 9
MIN_LENGTH = 4
MAX_LENGTH = 24
MAX_FRAMES = 6


def _workload(seed: int) -> tuple[tuple[int, ...], int]:
    """Deterministic pseudo-random workload; identical on every machine."""

    rng = random.Random(seed)
    length = rng.randrange(MIN_LENGTH, MAX_LENGTH)
    reference = tuple(rng.randrange(0, MAX_PAGES) for _ in range(length))
    frame_count = rng.randrange(1, MAX_FRAMES)
    return reference, frame_count


@pytest.mark.parametrize("seed", SEEDS)
def test_t1_outcomes_partition_the_reference_string(seed):
    reference, frame_count = _workload(seed)
    for algorithm in ALGORITHMS:
        result = run(reference, frame_count, algorithm)
        assert result.hits + result.faults == result.references
        assert result.hit_ratio + result.fault_ratio == Fraction(1)


@pytest.mark.parametrize("seed", SEEDS)
def test_t2_optimal_is_never_worse_than_any_other_policy(seed):
    reference, frame_count = _workload(seed)
    results = compare(reference, frame_count)
    optimal_faults = results["Optimal"].faults
    for name, result in results.items():
        if name == "Optimal":
            continue
        assert optimal_faults <= result.faults, (name, seed)


@pytest.mark.parametrize("seed", SEEDS)
def test_t3_lru_is_a_stack_algorithm(seed):
    """LRU faults must not increase when an extra frame is available."""

    reference, _ = _workload(seed)
    for frames in range(1, MAX_FRAMES):
        smaller = run(reference, frames, "LRU").faults
        larger = run(reference, frames + 1, "LRU").faults
        assert larger <= smaller, (seed, frames)


@pytest.mark.parametrize("seed", SEEDS)
def test_t4_ratios_are_exact_fractions(seed):
    reference, frame_count = _workload(seed)
    for algorithm in ALGORITHMS:
        result = run(reference, frame_count, algorithm)
        assert result.hit_ratio == Fraction(result.hits, result.references)
        assert result.fault_ratio == Fraction(result.faults, result.references)
        assert 0 <= result.hit_ratio <= 1
        assert 0 <= result.fault_ratio <= 1


@pytest.mark.parametrize("seed", SEEDS)
def test_t5_trace_length_equals_reference_length(seed):
    reference, frame_count = _workload(seed)
    for algorithm in ALGORITHMS:
        result = run(reference, frame_count, algorithm)
        assert len(result.steps) == len(reference)
        assert [step.page for step in result.steps] == list(reference)
        assert [step.index for step in result.steps] == list(
            range(1, len(reference) + 1)
        )


@pytest.mark.parametrize("length", [3, 4, 5])
def test_t6_optimal_faults_are_minimal_over_all_eviction_orders(length):
    """Exhaustive cross-check of T2 for every short reference string.

    For every reference string of the given length over pages {0, 1, 2} and for
    one or two frames, the number of faults produced by the Optimal policy must
    equal the minimum over *every* possible eviction choice, computed here by
    exhaustive search over resident sets. This is a complete proof of optimality
    for the enumerated space rather than a sampled check.
    """

    def explore(index, resident, faults):
        if index == len(reference):
            return faults
        page = reference[index]
        if page in resident:
            return explore(index + 1, resident, faults)
        if len(resident) < frames:
            return explore(index + 1, resident | {page}, faults + 1)
        best = None
        for victim in resident:
            nxt = (resident - {victim}) | {page}
            candidate = explore(index + 1, nxt, faults + 1)
            best = candidate if best is None else min(best, candidate)
        return best

    checked = 0
    for pages in itertools.product(range(3), repeat=length):
        reference = pages
        for frames in (1, 2):
            brute_force = explore(0, frozenset(), 0)
            assert run(reference, frames, "Optimal").faults == brute_force, (
                reference,
                frames,
            )
            checked += 1
    assert checked == (3 ** length) * 2


@pytest.mark.parametrize("seed", SEEDS)
def test_t7_faults_are_monotone_for_optimal_and_lru(seed):
    """Optimal and LRU never get worse as frames are added (Belady's anomaly
    does not apply to them)."""

    reference, _ = _workload(seed)
    for algorithm in ("Optimal", "LRU"):
        for frames in range(1, MAX_FRAMES):
            smaller = run(reference, frames, algorithm).faults
            larger = run(reference, frames + 1, algorithm).faults
            assert larger <= smaller, (algorithm, seed, frames)
