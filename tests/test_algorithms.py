"""Hand-traced expectations for the extra algorithms (LFU, MRU, Clock)."""

from prv.engine import run

MIXED = (1, 2, 1, 2, 3, 4, 1)


def test_mixed_workload_expected_faults():
    # Hand trace of (1, 2, 1, 2, 3, 4, 1) with 3 frames.
    # FIFO/LRU/Clock evict on steps 6 and 7 (5 faults); Optimal and MRU evict
    # only on step 6 (4 faults). LFU is 4 as well: page 3 arrives while frame 3
    # is still empty (step 5), so the first eviction happens at step 6, where
    # page 3 has the lowest reference count (1) and is replaced.
    expected = {
        "FIFO": 5,
        "LRU": 5,
        "Optimal": 4,
        "LFU": 4,
        "MRU": 4,
        "Clock": 5,
    }
    for algorithm, faults in expected.items():
        result = run(MIXED, 3, algorithm)
        assert result.faults == faults, algorithm


def test_mru_evicts_the_most_recent_page():
    result = run(MIXED, 3, "MRU")
    step_six = result.steps[5]
    assert step_six.page == 4
    assert step_six.evicted == 3  # page 3 was the most recently loaded


def test_clock_gives_a_second_chance():
    # Both pages 1 and 2 are marked used before page 4 arrives, so the clock
    # hand clears both reference bits and evicts page 1 on its second pass.
    result = run((1, 2, 1, 2, 4), 2, "Clock")
    assert result.steps[-1].evicted == 1


def test_lfu_evicts_the_least_frequent_page():
    result = run((1, 2, 1, 3), 2, "LFU")
    assert result.steps[3].evicted == 2
