"""Structural invariants for every algorithm, frame count and workload."""

import random

import pytest

from prv.algorithms import ALGORITHMS
from prv.engine import compare, run

ALGORITHM_NAMES = tuple(ALGORITHMS)


def _random_references(count, page_range, seed):
    rng = random.Random(seed)
    return tuple(rng.randrange(page_range) for _ in range(count))


@pytest.mark.parametrize("frames", [1, 2, 3, 5, 8, 12])
@pytest.mark.parametrize("algorithm", ALGORITHM_NAMES)
def test_trace_invariants(algorithm, frames):
    reference = _random_references(60, 10, seed=frames * 100 + len(algorithm))
    result = run(reference, frames, algorithm)
    assert len(result.steps) == len(reference)
    assert result.hits + result.faults == len(reference)
    for step in result.steps:
        assert len(step.frames) == frames
        resident = [page for page in step.frames if page is not None]
        assert len(resident) == len(set(resident))
        assert step.frames[step.slot] == step.page
        if step.hit:
            assert step.evicted is None
        else:
            assert step.fault
        if step.evicted is not None:
            assert step.evicted not in step.frames
            assert step.evicted != step.page


@pytest.mark.parametrize("algorithm", ALGORITHM_NAMES)
def test_determinism(algorithm):
    reference = (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5)
    first = run(reference, 3, algorithm)
    second = run(reference, 3, algorithm)
    assert first == second


def test_compare_returns_all_six_algorithms_in_order():
    results = compare((1, 2, 3), 2)
    assert tuple(results) == ALGORITHM_NAMES
    assert all(result.algorithm == name for name, result in results.items())


@pytest.mark.parametrize("algorithm", ALGORITHM_NAMES)
def test_single_frame_always_faults_on_a_new_page(algorithm):
    result = run((1, 2, 3, 1), 1, algorithm)
    assert result.steps[0].fault
    assert result.steps[1].evicted == 1
    assert result.steps[2].evicted == 2
    assert result.steps[3].evicted == 3
    assert result.faults == 4


@pytest.mark.parametrize("algorithm", ALGORITHM_NAMES)
def test_all_hits_when_working_set_fits(algorithm):
    reference = (1, 2, 1, 2, 1)
    result = run(reference, 4, algorithm)
    assert result.faults == 2
    assert result.hits == 3
