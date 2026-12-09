"""Hand-traced golden values for the assignment's reference workloads.

The counts below were derived by hand from the algorithm definitions (not by
copying engine output), then locked here as regression oracles.
"""

import pytest

from prv.engine import run

SAMPLE = (7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2)
BELADY = (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5)


@pytest.mark.parametrize(
    "algorithm,expected_faults",
    [("FIFO", 10), ("LRU", 9), ("Optimal", 7)],
)
def test_standard_textbook_workload_three_frames(algorithm, expected_faults):
    result = run(SAMPLE, 3, algorithm)
    assert result.references == 13
    assert result.faults == expected_faults
    assert result.hits == 13 - expected_faults
    assert result.faults + result.hits == result.references


def test_fifo_eviction_order_on_sample():
    result = run(SAMPLE, 3, "FIFO")
    first_four = result.steps[:4]
    assert [step.page for step in first_four] == [7, 0, 1, 2]
    assert [step.fault for step in first_four] == [True, True, True, True]
    assert first_four[3].evicted == 7
    assert first_four[3].frames == (2, 0, 1)


def test_lru_keeps_recently_used_page():
    result = run(SAMPLE, 3, "LRU")
    assert result.steps[3].evicted == 7
    assert result.steps[4].hit  # reference 0 still resident
    assert result.steps[5].evicted == 1
    assert result.faults == 9


def test_optimal_breaks_never_used_ties_by_lowest_page():
    result = run(SAMPLE, 3, "Optimal")
    # At step 4 the resident pages 7, 1 and 0 will next be used at never, never
    # and step 6. The tie between 7 and 1 is broken by the lower page number.
    assert result.steps[3].evicted == 1
    assert result.steps[5].evicted == 7
    assert result.faults == 7


def test_repeated_page_is_a_hit():
    result = run((5, 5, 5, 5), 2, "FIFO")
    assert result.steps[0].fault
    assert all(step.hit for step in result.steps[1:])
    assert result.faults == 1
