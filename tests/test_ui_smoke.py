"""Offscreen smoke tests for the PyQt5 interface.

``QT_QPA_PLATFORM`` is forced to ``offscreen`` before PyQt5 is imported so the
suite never opens a window, and the module is skipped cleanly when PyQt5 is
unavailable. The golden fault counts mirror tests/test_known_workloads.py.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # must precede PyQt5 import

import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtWidgets import QApplication  # noqa: E402

import prv.theme as theme  # noqa: E402
from prv.models import RunResult  # noqa: E402
from prv.ui.main_window import MainWindow  # noqa: E402
from prv.ui.widgets import FrameCell  # noqa: E402

REFERENCE = "7 0 1 2 0 3 0 4 2 3 0 3 2"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.qss())
    yield app


@pytest.fixture()
def window(qapp):
    win = MainWindow()
    yield win
    win.deleteLater()
    QApplication.processEvents()


def run_reference(window, text: str = REFERENCE) -> None:
    window.set_reference_text(text)
    window.run_selected()


def test_empty_state_before_first_run(window):
    assert window.current_result() is None
    assert window.current_step_index() is None
    assert window.frame_cells == []
    assert not window.empty_note.isHidden()
    assert "Press Run" in window.empty_note.text()
    assert window.timeline.count() == 0


def test_run_builds_frame_grid_and_trace(window):
    run_reference(window)

    result = window.current_result()
    assert isinstance(result, RunResult)
    assert result.algorithm == "FIFO"
    assert result.references == 13
    assert window.current_step_index() == 13  # Run selects the final step

    assert len(window.frame_cells) == 3  # frames spinbox default
    assert all(isinstance(cell, FrameCell) for cell in window.frame_cells)
    assert len(window.chip_group.buttons()) == 13
    assert window.timeline.count() == 13
    assert window.step_table.rowCount() == 13
    assert window.step_button.isEnabled()
    assert window.empty_note.isHidden()  # replaced by the populated frame grid
    assert window.grid_host.isHidden() is False


def test_fault_step_marks_cells(window):
    run_reference(window)
    window.select_step(1)  # page 7 faults into empty frame 1

    assert window.current_step_index() == 1
    fault_cells = [cell for cell in window.frame_cells if "FAULT" in cell.state_text]
    assert len(fault_cells) == 1
    assert fault_cells[0].frame_state == "fault"
    assert fault_cells[0].page_text == "7"
    assert fault_cells[0].is_selected
    assert [cell for cell in window.frame_cells if "HIT" in cell.state_text] == []


def test_hit_step_marks_cells(window):
    run_reference(window)
    window.select_step(5)  # page 0 hits in frame 2

    hit_cells = [cell for cell in window.frame_cells if "HIT" in cell.state_text]
    assert len(hit_cells) == 1
    assert hit_cells[0].frame_state == "hit"
    assert hit_cells[0].page_text == "0"


def test_algorithm_badge_switches(window):
    for required in ("FIFO", "LRU", "Optimal"):
        window.algorithm_combo.setCurrentText(required)
        assert window.algorithm_badge.property("badge") == "ok"
        assert window.algorithm_badge.text() == "required by the sheet"
    for extra in ("LFU", "MRU", "Clock"):
        window.algorithm_combo.setCurrentText(extra)
        assert window.algorithm_badge.property("badge") == "extra"
        assert window.algorithm_badge.text() == "extra algorithm"


def test_invalid_input_shows_warn_badge_and_disables_run(window):
    for bad in ("7 x 1", "-3 5", ""):
        window.set_reference_text(bad)
        assert not window.warn_badge.isHidden()
        assert window.warn_badge.text()  # readable message
        assert not window.run_button.isEnabled()

    window.set_reference_text(REFERENCE)
    assert window.warn_badge.isHidden()
    assert window.run_button.isEnabled()


def test_step_button_gated_until_run(window):
    window.set_reference_text(REFERENCE)
    assert not window.step_button.isEnabled()

    window.run_selected()
    assert window.step_button.isEnabled()

    window.step_forward()  # Run left the playhead on the final step -> wraps to 1
    assert window.current_step_index() == 1
    window.step_forward()
    assert window.current_step_index() == 2


def test_select_step_clamps_to_trace(window):
    run_reference(window)
    window.select_step(99)
    assert window.current_step_index() == 13
    window.select_step(0)
    assert window.current_step_index() == 1


def test_stats_update_after_run(window):
    run_reference(window)
    assert window.stat_cells["references"].value_text == "13"
    assert window.stat_cells["hits"].value_text == "3"
    assert window.stat_cells["faults"].value_text == "10"
    assert window.stat_cells["hit rate"].value_text == "23.1%"
    assert window.stat_cells["fault rate"].value_text == "76.9%"


def test_reset_clears_trace(window):
    run_reference(window)
    window.reset_view()

    assert window.current_result() is None
    assert window.current_step_index() is None
    assert window.frame_cells == []
    assert window.chip_group.buttons() == []
    assert window.timeline.count() == 0
    assert window.step_table.rowCount() == 0
    assert not window.step_button.isEnabled()
    assert not window.empty_note.isHidden()
    assert window.stat_cells["faults"].value_text == "\u2014"


def test_run_all_populates_comparison_and_ledger(window):
    run_reference(window, "1 2 3 1")
    window.run_all_algorithms()

    assert window.comparison_table.rowCount() == 6
    for row in range(6):
        assert window.comparison_table.item(row, 1).text() == "4"
        assert window.comparison_table.item(row, 3).text() != "\u2014"
    assert window.ledger_table.rowCount() == 6
    assert window.ledger_table.item(0, 1).text() != "\u2014"


def test_next_use_column_only_for_optimal(window):
    run_reference(window, "1 2 3 1")  # FIFO
    assert window.step_table.item(0, 5).text() == "\u2014"

    window.algorithm_combo.setCurrentText("Optimal")
    window.run_selected()
    # Page 1 referenced at step 1 is next used at step 4.
    assert window.step_table.item(0, 5).text() == "4"
