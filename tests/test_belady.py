"""Belady's anomaly: FIFO can fault more often with more frames."""

from prv.engine import run

BELADY = (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5)


def test_fifo_belady_anomaly():
    three = run(BELADY, 3, "FIFO")
    four = run(BELADY, 4, "FIFO")
    assert three.faults == 9
    assert four.faults == 10
    assert four.faults > three.faults


def test_lru_and_optimal_on_the_anomaly_string():
    assert run(BELADY, 3, "LRU").faults == 10
    assert run(BELADY, 3, "Optimal").faults == 7
