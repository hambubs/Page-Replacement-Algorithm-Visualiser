"""The main application window.

A single warm-ivory page: header, controls card, four tabs (Simulation,
Step Table, Comparison, Summary) and a dark console strip. All styling comes
from ``prv.theme.qss()`` — this module adds no colours of its own. There are no
modal dialogs: validation problems appear in the inline warn badge and are
mirrored in the console in the theme error colour.

Public API (used by ``tools/capture_screenshots.py`` and
``tests/test_ui_smoke.py``):

- ``MainWindow()``
- ``.set_reference_text(text)``
- ``.run_selected()``
- ``.step_forward()``
- ``.select_step(step_number)`` — 1-based, matching ``Step.index``
- ``.run_all_algorithms()``
- ``.current_result()`` — ``RunResult | None``
- ``.current_step_index()`` — ``int | None`` (1-based step number)

Test seams: ``.frame_cells``, ``.algorithm_combo``, ``.algorithm_badge``,
``.warn_badge``, ``.run_button``, ``.step_button``, ``.stat_cells``, ``.tabs``,
``.timeline``, ``.step_table``, ``.comparison_table``, ``.ledger_table``,
``.console``, ``.chip_group``, ``.empty_note``.
"""

from __future__ import annotations

from html import escape
from typing import Dict, List, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import prv.theme as theme
from prv.algorithms import ALGORITHMS
from prv.engine import compare, run
from prv.models import RunResult
from prv.stats import percent
from prv.ui.widgets import FrameCell, MessageBadge, StatCell, StepChip, repolish
from prv.validation import InputError, parse_reference

EMPTY_GRID_TEXT = "Press Run to simulate the reference string."
GRID_COLUMNS = 4
STAT_NAMES = ("references", "hits", "faults", "hit rate", "fault rate")
STEP_TABLE_HEADERS = ("Step", "Reference", "Frames", "Result", "Evicted", "Next use")
COMPARISON_HEADERS = ("algorithm", "references", "hits", "faults", "hit rate", "fault rate")


def _configure_table(table: QTableWidget) -> None:
    """Shared table presentation: read-only rows, alternating colours."""

    table.verticalHeader().setVisible(False)
    # Pin the row height: the stylesheet's item padding otherwise leaves the
    # section size to the font metrics, which makes the table height (and so
    # whether a table scrolls) depend on when it was measured.
    table.verticalHeader().setDefaultSectionSize(30)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    # Stretching the last section was what left one column filling ~70% of
    # the table; each table now sets its own per-section resize modes.
    table.horizontalHeader().setStretchLastSection(False)


class MainWindow(QMainWindow):
    """The desktop visualiser. See the module docstring for the public API."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("appRoot")
        self.setWindowTitle("Page Replacement Algorithm Visualiser")
        self.resize(1280, 820)
        self.setMinimumSize(1024, 680)

        # --- state -----------------------------------------------------------
        self._result: Optional[RunResult] = None
        self._runs: Dict[str, RunResult] = {}
        self._step: Optional[int] = None  # 1-based step number, like Step.index
        self._updating = False  # re-entrancy guard for programmatic selection
        self._last_error_message = None  # last validation error sent to the console
        self.frame_cells: List[FrameCell] = []

        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(22, 16, 22, 14)
        root.setSpacing(12)

        root.addWidget(self._build_header())
        root.addWidget(self._build_controls())
        root.addWidget(self._build_tabs(), 1)
        root.addWidget(self._build_console())

        self._update_stats()
        self._update_comparison()
        self._update_summary_ledger()
        self._validate_input("", log_error=False)
        self._log("engine ready \u00b7 type a reference string and press Run")

    # ------------------------------------------------------------------ header

    def _build_header(self) -> QWidget:
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.eyebrow = QLabel("COMPUTER ARCHITECTURE \u00b7 DFIS ACTIVITY", box)
        self.eyebrow.setObjectName("eyebrowLabel")
        font = self.eyebrow.font()
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.3)
        self.eyebrow.setFont(font)

        self.title = QLabel("Page Replacement Algorithm Visualiser", box)
        self.title.setObjectName("titleLabel")

        rail = QFrame(box)
        rail.setObjectName("noteRail")
        rail_layout = QHBoxLayout(rail)
        rail_layout.setContentsMargins(0, 2, 0, 2)
        self.note = QLabel(
            "Steps a page-reference string through FIFO, LRU, Optimal, LFU, MRU and "
            "Clock one access at a time \u2014 every fault count comes from the "
            "pytest-tested simulation engine.",
            rail,
        )
        self.note.setObjectName("noteLabel")
        self.note.setWordWrap(True)
        rail_layout.addWidget(self.note)

        layout.addWidget(self.eyebrow)
        layout.addWidget(self.title)
        layout.addWidget(rail)
        return box

    # ---------------------------------------------------------------- controls

    def _build_controls(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("cssClass", "card")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        algorithm_label = QLabel("Algorithm", card)
        self.algorithm_combo = QComboBox(card)
        for name in ALGORITHMS:  # FIFO, LRU, Optimal, LFU, MRU, Clock
            self.algorithm_combo.addItem(name)
        self.algorithm_badge = QLabel(card)
        self._set_badge(self.algorithm_badge, "ok", "required by the sheet")
        self.algorithm_combo.currentTextChanged.connect(
            lambda _text: self._update_algorithm_badge()
        )

        reference_label = QLabel("Reference string", card)
        self.reference_edit = QLineEdit(card)
        self.reference_edit.setPlaceholderText("e.g. 7 0 1 2 0 3 0 4 2 3 0 3 2")
        self.reference_edit.setClearButtonEnabled(True)
        self.reference_edit.textChanged.connect(self._validate_input)

        frames_label = QLabel("Frames", card)
        self.frames_spin = QSpinBox(card)
        self.frames_spin.setRange(1, 12)
        self.frames_spin.setValue(3)
        self.frames_spin.valueChanged.connect(self._on_frames_changed)

        pace_label = QLabel("ms per step", card)
        self.pace_spin = QSpinBox(card)
        self.pace_spin.setRange(100, 1500)
        self.pace_spin.setValue(400)
        self.pace_spin.setSingleStep(50)
        self.pace_spin.setToolTip("Pace of the step-through demonstration.")

        self.run_button = QPushButton("Run", card)
        self._set_variant(self.run_button, "primary")
        self.run_button.clicked.connect(self.run_selected)

        self.step_button = QPushButton("Step", card)
        self._set_variant(self.step_button, "ghost")
        self.step_button.setEnabled(False)
        self.step_button.clicked.connect(self.step_forward)

        self.reset_button = QPushButton("Reset", card)
        self._set_variant(self.reset_button, "ghost")
        self.reset_button.clicked.connect(self.reset_view)

        self.run_all_button = QPushButton("Run all", card)
        self._set_variant(self.run_all_button, "ghost")
        self.run_all_button.clicked.connect(self.run_all_algorithms)

        self.warn_badge = MessageBadge(card)
        self.warn_badge.setProperty("badge", "warn")
        self.warn_badge.setHidden(True)
        self.warn_badge.setMaximumWidth(760)

        # Shown when the displayed trace no longer matches the inputs, so a
        # stale simulation is never mistaken for the current one.
        self.stale_note = MessageBadge(card)
        self.stale_note.setProperty("badge", "warn")
        self.stale_note.setHidden(True)
        self.stale_note.setMaximumWidth(760)

        grid.addWidget(algorithm_label, 0, 0)
        grid.addWidget(self.algorithm_combo, 0, 1)
        grid.addWidget(self.algorithm_badge, 0, 2)
        grid.addWidget(reference_label, 0, 3)
        grid.addWidget(self.reference_edit, 0, 4, 1, 2)

        grid.addWidget(frames_label, 1, 0)
        grid.addWidget(self.frames_spin, 1, 1)
        grid.addWidget(pace_label, 1, 2)
        grid.addWidget(self.pace_spin, 1, 3)

        buttons = QWidget(card)
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_layout.addStretch(1)
        for button in (
            self.run_button,
            self.step_button,
            self.reset_button,
            self.run_all_button,
        ):
            buttons_layout.addWidget(button)
        grid.addWidget(buttons, 1, 4, 1, 2)

        # The warning and stale-trace badges are compact pills: they sit at
        # their own width on the left instead of stretching into a full-width
        # strip that reads like a text field.  Each is a direct child of the
        # grid: an intermediate QWidget or sub-layout does not propagate a
        # wrapped label's height-for-width, so the text would be clipped.
        grid.addWidget(self.warn_badge, 2, 0, 1, 6, Qt.AlignLeft)
        grid.addWidget(self.stale_note, 3, 0, 1, 6, Qt.AlignLeft)
        grid.setColumnStretch(4, 1)
        grid.setColumnStretch(5, 1)
        return card

    # -------------------------------------------------------------------- tabs

    def _build_tabs(self) -> QTabWidget:
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_simulation_tab(), "Simulation")
        self.tabs.addTab(self._build_step_table_tab(), "Step Table")
        self.tabs.addTab(self._build_comparison_tab(), "Comparison")
        self.tabs.addTab(self._build_summary_tab(), "Summary")
        # The caption weight is set on the widget font rather than in the
        # stylesheet: a `font-weight` on QTabBar::tab makes Qt size the tab
        # from one font metric and paint the caption with another, which
        # clipped the leading glyph of "Simulation" and "Summary".
        tab_font = self.tabs.tabBar().font()
        tab_font.setWeight(QFont.DemiBold)
        self.tabs.tabBar().setFont(tab_font)
        return self.tabs

    def _build_simulation_tab(self) -> QWidget:
        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setChildrenCollapsible(False)

        # Left card: frame grid + step chips.
        left = QFrame(splitter)
        left.setProperty("cssClass", "card")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 12, 14, 12)
        left_layout.setSpacing(8)

        grid_title = QLabel("Frame grid", left)
        grid_title.setObjectName("sectionTitle")
        left_layout.addWidget(grid_title)

        self.empty_note = QLabel(EMPTY_GRID_TEXT, left)
        self.empty_note.setObjectName("noteLabel")
        self.empty_note.setWordWrap(True)
        # The note belongs directly under the heading, not floating in the
        # middle of the card: it keeps its natural height and the card puts
        # the remaining space below it.
        self.empty_note.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        left_layout.addWidget(self.empty_note)

        self.grid_host = QWidget(left)
        self.grid_host.setHidden(True)
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(10)
        left_layout.addWidget(self.grid_host)

        chips_title = QLabel("Steps", left)
        chips_title.setObjectName("noteLabel")
        left_layout.addWidget(chips_title)

        chips_scroll = QScrollArea(left)
        chips_scroll.setWidgetResizable(True)
        chips_scroll.setFixedHeight(46)
        chips_scroll.setFocusPolicy(Qt.NoFocus)
        chips_host = QWidget()
        self.chips_layout = QHBoxLayout(chips_host)
        self.chips_layout.setContentsMargins(0, 0, 0, 0)
        self.chips_layout.setSpacing(4)
        chips_scroll.setWidget(chips_host)
        left_layout.addWidget(chips_scroll)

        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        self.chip_group.idClicked.connect(self._on_chip_clicked)
        left_layout.addStretch(1)

        # Right card: event timeline.
        right = QFrame(splitter)
        right.setProperty("cssClass", "card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(14, 12, 14, 12)
        right_layout.setSpacing(8)

        timeline_title = QLabel("Timeline", right)
        timeline_title.setObjectName("sectionTitle")
        right_layout.addWidget(timeline_title)

        self.timeline = QListWidget(right)
        self.timeline.setObjectName("timelineList")
        self.timeline.currentRowChanged.connect(self._on_timeline_row_changed)
        right_layout.addWidget(self.timeline, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 11)
        splitter.setStretchFactor(1, 9)
        splitter.setSizes([660, 540])
        return splitter

    def _build_step_table_tab(self) -> QWidget:
        card = QFrame(self)
        card.setProperty("cssClass", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("Step table", card)
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        self.step_table = QTableWidget(0, len(STEP_TABLE_HEADERS), card)
        self.step_table.setHorizontalHeaderLabels(STEP_TABLE_HEADERS)
        _configure_table(self.step_table)
        # Six equal columns: every column carries a short value, so even
        # widths read better than one column stretched across the table.
        self.step_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        self.step_table.cellClicked.connect(self._on_step_table_clicked)
        layout.addWidget(self.step_table, 1)
        return card

    def _build_comparison_tab(self) -> QWidget:
        card = QFrame(self)
        card.setProperty("cssClass", "card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        title = QLabel("Algorithm comparison", card)
        title.setObjectName("sectionTitle")
        outer.addWidget(title)

        self.comparison_note = QLabel("", card)
        self.comparison_note.setObjectName("noteLabel")
        self.comparison_note.setWordWrap(True)
        outer.addWidget(self.comparison_note)

        charts_host = QWidget(card)
        charts_layout = QHBoxLayout(charts_host)
        charts_layout.setContentsMargins(0, 0, 0, 0)
        charts_layout.setSpacing(10)
        self.chart_box_left = QVBoxLayout()
        self.chart_box_right = QVBoxLayout()
        charts_layout.addLayout(self.chart_box_left, 1)
        charts_layout.addLayout(self.chart_box_right, 1)
        outer.addWidget(charts_host, 1)

        self.comparison_table = QTableWidget(0, len(COMPARISON_HEADERS), card)
        self.comparison_table.setHorizontalHeaderLabels(COMPARISON_HEADERS)
        _configure_table(self.comparison_table)
        # Six equal columns: the table is a compact summary, and equal widths
        # keep the numbers next to their algorithm names.
        self.comparison_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        outer.addWidget(self.comparison_table)
        return card

    def _build_summary_tab(self) -> QWidget:
        card = QFrame(self)
        card.setProperty("cssClass", "card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        title = QLabel("Summary", card)
        title.setObjectName("sectionTitle")
        outer.addWidget(title)

        strip = QWidget(card)
        strip_layout = QHBoxLayout(strip)
        strip_layout.setContentsMargins(0, 0, 0, 0)
        strip_layout.setSpacing(10)
        self.stat_cells: Dict[str, StatCell] = {}
        for name in STAT_NAMES:
            cell = StatCell(name, strip)
            self.stat_cells[name] = cell
            strip_layout.addWidget(cell, 1)
        outer.addWidget(strip)

        ledger_title = QLabel("Fault ledger", card)
        ledger_title.setObjectName("sectionTitle")
        outer.addWidget(ledger_title)

        self.ledger_table = QTableWidget(0, 2, card)
        self.ledger_table.setHorizontalHeaderLabels(("algorithm", "faults"))
        _configure_table(self.ledger_table)
        self.ledger_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents
        )
        # A two-column ledger reads best at its natural width; stretching it
        # across the card pushed the fault counts far from their algorithms.
        self.ledger_table.setMaximumWidth(420)
        outer.addWidget(self.ledger_table)
        outer.addStretch(1)
        return card

    # ----------------------------------------------------------------- console

    def _build_console(self) -> QPlainTextEdit:
        self.console = QPlainTextEdit(self)
        self.console.setObjectName("consolePanel")
        self.console.setReadOnly(True)
        self.console.setMaximumHeight(120)
        self.console.setPlaceholderText("engine console \u2014 runs, resets and errors are logged here")
        return self.console

    # -------------------------------------------------------------- public API

    def set_reference_text(self, text: str) -> None:
        """Set the reference string. Triggers inline validation."""

        self.reference_edit.setText(text)

    def run_selected(self) -> None:
        """Run the selected algorithm over the current reference string."""

        reference = self._validated_reference()
        if reference is None:
            return
        try:
            result = run(
                reference, self.frames_spin.value(), self.algorithm_combo.currentText()
            )
        except InputError as exc:  # defensive: spinbox keeps frames valid
            self._handle_input_error(exc)
            return
        self._result = result
        self._runs = {result.algorithm: result}
        self._after_new_trace(result)
        self._log(
            f"run {result.algorithm} \u00b7 {result.references} references \u00b7 "
            f"{result.frame_count} frames \u00b7 {result.faults} faults"
        )

    def step_forward(self) -> None:
        """Walk the current trace one step forward (wraps to step 1 at the end)."""

        if self._result is None or not self._result.steps:
            return
        count = len(self._result.steps)
        if self._step is None or self._step >= count:
            self._step = 1
        else:
            self._step += 1
        self._render_step()

    def select_step(self, step_number: int) -> None:
        """Select a step by its 1-based number (clamped to the trace length)."""

        if self._result is None or not self._result.steps:
            return
        self._step = max(1, min(int(step_number), len(self._result.steps)))
        self._render_step()

    def run_all_algorithms(self) -> None:
        """Run all six algorithms on the current reference string."""

        reference = self._validated_reference()
        if reference is None:
            return
        try:
            self._runs = compare(reference, self.frames_spin.value())
        except InputError as exc:  # defensive
            self._handle_input_error(exc)
            return
        current = self.algorithm_combo.currentText()
        self._result = self._runs.get(current) or next(iter(self._runs.values()))
        self._after_new_trace(self._result)
        self._log(
            f"run all \u00b7 {len(self._runs)} algorithms \u00b7 "
            f"{self._result.references} references \u00b7 "
            f"{self._result.frame_count} frames \u00b7 "
            f"{self._result.faults} faults on {self._result.algorithm}"
        )

    def reset_view(self) -> None:
        """Clear the trace back to the empty state."""

        self._result = None
        self._runs = {}
        self._step = None

        self.empty_note.setHidden(False)
        self.grid_host.setHidden(True)
        for cell in self.frame_cells:
            self.grid_layout.removeWidget(cell)
            cell.setParent(None)
            cell.deleteLater()
        self.frame_cells.clear()
        self._clear_chips()
        self.timeline.clear()
        self.step_table.setRowCount(0)

        self.step_button.setEnabled(False)
        self._update_stats()
        self._update_comparison()
        self._update_summary_ledger()
        self._log("reset \u00b7 trace cleared")

    def current_result(self) -> Optional[RunResult]:
        """The trace of the most recent run, or ``None`` before any run."""

        return self._result

    def current_step_index(self) -> Optional[int]:
        """The inspected step number (1-based, like ``Step.index``) or ``None``."""

        return self._step

    # ------------------------------------------------------------- run helpers

    def _after_new_trace(self, result: RunResult) -> None:
        """Rebuild every trace-driven view and select the final step."""

        self._rebuild_frame_grid(result.frame_count)
        self._rebuild_chips(result)
        self._updating = True
        try:
            self.timeline.clear()
            for step in result.steps:
                mark = "HIT" if step.hit else "FAULT"
                self.timeline.addItem(
                    f"step {step.index} \u00b7 page {step.page} \u00b7 {mark} \u00b7 {step.note}"
                )
        finally:
            self._updating = False
        self._rebuild_step_table(result)

        self.step_button.setEnabled(True)
        self._step = len(result.steps)
        self._render_step()
        self._update_stats()
        self._update_comparison()
        self._update_summary_ledger()
        self._update_stale_note()

    def _validated_reference(self) -> Optional[tuple]:
        try:
            return parse_reference(self.reference_edit.text())
        except InputError as exc:
            self._handle_input_error(exc)
            return None

    def _handle_input_error(self, exc: InputError) -> None:
        self._show_warn(str(exc))
        self.run_button.setEnabled(False)
        self._log_error(str(exc))

    # ------------------------------------------------------------- validation

    def _validate_input(self, _text: str = "", log_error: bool = True) -> None:
        """Inline validation: warn badge + disabled Run, never a modal dialog.

        ``log_error=False`` is used once, for the empty field at start-up: the
        badge should explain the empty state, but the console must not open
        with an error the user has not caused.
        """

        try:
            parse_reference(self.reference_edit.text())
        except InputError as exc:
            # Log the first failure of an edit, not every keystroke: the
            # console should record the mistake once, in the error colour.
            message = str(exc)
            if log_error and message != self._last_error_message:
                self._log_error(message)
                self._last_error_message = message
            self._show_warn(message)
            self.run_button.setEnabled(False)
        else:
            self._clear_warn()
            self.run_button.setEnabled(True)
            self._last_error_message = None
        # An edit after a run leaves the displayed trace stale, so Step is only
        # enabled while the reference string and the frame count still match
        # the trace that was actually simulated.
        self.step_button.setEnabled(self._trace_matches_inputs())
        self._update_stale_note()

    def _trace_matches_inputs(self) -> bool:
        """True when the displayed trace was produced by the current inputs.

        Comparing the *parsed* reference means that re-spacing or re-comma-ing
        the same string does not invalidate the trace.
        """

        result = self._result
        if result is None:
            return False
        try:
            reference = parse_reference(self.reference_edit.text())
        except InputError:
            return False
        return (
            reference == result.reference
            and self.frames_spin.value() == result.frame_count
        )

    def _on_frames_changed(self, _value: int) -> None:
        """A frame-count change makes the displayed trace stale too."""

        self.step_button.setEnabled(self._trace_matches_inputs())
        self._update_stale_note()

    def _update_stale_note(self) -> None:
        """Say so when the visible trace no longer matches the current input.

        The trace is deliberately not wiped when the input changes: the user
        may be mid-edit and would lose the run they are inspecting. Instead
        the mismatch is stated on screen, so a stale simulation can never be
        mistaken for the current one.
        """

        result = self._result
        if result is None or self._trace_matches_inputs():
            self.stale_note.setHidden(True)
            return
        self._set_message_badge(
            self.stale_note,
            "Inputs changed \u2014 this view still shows the previous run "
            f"({result.algorithm}, {result.references} references, "
            f"{result.frame_count} frames). Press Run to simulate the current "
            "input.",
        )

    def _show_warn(self, message: str) -> None:
        self._set_message_badge(self.warn_badge, message)

    @staticmethod
    def _set_message_badge(label: MessageBadge, message: str) -> None:
        """Replace a message badge's text and show it."""

        label.set_message(message)

    def _clear_warn(self) -> None:
        self.warn_badge.setText("")
        self.warn_badge.setHidden(True)

    # ------------------------------------------------------------- frame grid

    def _rebuild_frame_grid(self, frame_count: int) -> None:
        while len(self.frame_cells) > frame_count:
            cell = self.frame_cells.pop()
            self.grid_layout.removeWidget(cell)
            cell.setParent(None)
            cell.deleteLater()
        while len(self.frame_cells) < frame_count:
            self.frame_cells.append(FrameCell(len(self.frame_cells), self.grid_host))
        for index, cell in enumerate(self.frame_cells):
            self.grid_layout.addWidget(cell, index // GRID_COLUMNS, index % GRID_COLUMNS)
        self.empty_note.setHidden(True)
        self.grid_host.setHidden(False)

    # ------------------------------------------------------------------- chips

    def _rebuild_chips(self, result: RunResult) -> None:
        self._clear_chips()
        for step in result.steps:
            chip = StepChip(step.index)
            self.chip_group.addButton(chip, step.index)
            self.chips_layout.addWidget(chip)

    def _clear_chips(self) -> None:
        for button in list(self.chip_group.buttons()):
            self.chip_group.removeButton(button)
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    # -------------------------------------------------------------- step table

    def _rebuild_step_table(self, result: RunResult) -> None:
        table = self.step_table
        table.setRowCount(0)
        table.setRowCount(len(result.steps))
        for row, step in enumerate(result.steps):
            frames_text = " ".join(
                "\u2013" if page is None else str(page) for page in step.frames
            )
            values = (
                str(step.index),
                str(step.page),
                frames_text,
                "HIT" if step.hit else "FAULT",
                "\u2014" if step.evicted is None else str(step.evicted),
                self._next_use_text(result, step),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column != 2:
                    item.setTextAlignment(Qt.AlignCenter)
                table.setItem(row, column, item)

    @staticmethod
    def _next_use_text(result: RunResult, step) -> str:
        """Next use of the referenced page; only shown for Optimal."""

        if result.algorithm != "Optimal":
            return "\u2014"
        if step.slot < len(step.next_use):
            value = step.next_use[step.slot]
            return "never" if value is None else str(value)
        return "\u2014"

    # ------------------------------------------------------------ step rendering

    def _render_step(self) -> None:
        result = self._result
        if result is None or self._step is None or not result.steps:
            return
        # Clamp explicitly: ``min(self._step, len(...)) - 1`` would wrap to the
        # last step if ``_step`` were ever 0, silently showing the wrong row.
        step_number = max(1, min(self._step, len(result.steps)))
        step = result.steps[step_number - 1]

        for cell in self.frame_cells:
            page = step.frames[cell.slot] if cell.slot < len(step.frames) else None
            if page is None:
                cell.set_frame(None, "empty")
            elif step.fault and cell.slot == step.slot:
                cell.set_frame(
                    page, "fault", selected=True, evicted=step.evicted is not None
                )
            elif step.hit and cell.slot == step.slot:
                cell.set_frame(page, "hit", selected=True)
            else:
                cell.set_frame(page, "past")

        self._updating = True
        try:
            for chip in self.chip_group.buttons():
                chip.setChecked(chip.step_number == step.index)
            if 0 <= step.index - 1 < self.timeline.count():
                self.timeline.setCurrentRow(step.index - 1)
            if 0 <= step.index - 1 < self.step_table.rowCount():
                self.step_table.selectRow(step.index - 1)
        finally:
            self._updating = False

        self._update_comparison_charts()

    # -------------------------------------------------------------------- slots

    def _on_chip_clicked(self, step_number: int) -> None:
        self.select_step(step_number)

    def _on_timeline_row_changed(self, row: int) -> None:
        if self._updating or row < 0:
            return
        self.select_step(row + 1)

    def _on_step_table_clicked(self, row: int, _column: int) -> None:
        self.select_step(row + 1)

    def _update_algorithm_badge(self) -> None:
        name = self.algorithm_combo.currentText()
        if name in theme.REQUIRED_ALGORITHMS:
            self._set_badge(self.algorithm_badge, "ok", "required by the sheet")
        else:
            self._set_badge(self.algorithm_badge, "extra", "extra algorithm")

    # ------------------------------------------------------------------- stats

    def _update_stats(self) -> None:
        result = self._result
        if result is None:
            for name in STAT_NAMES:
                self.stat_cells[name].set_value("\u2014")
            return
        self.stat_cells["references"].set_value(str(result.references))
        self.stat_cells["hits"].set_value(str(result.hits))
        self.stat_cells["faults"].set_value(str(result.faults))
        self.stat_cells["hit rate"].set_value(percent(result.hit_ratio))
        self.stat_cells["fault rate"].set_value(percent(result.fault_ratio))

    def _update_summary_ledger(self) -> None:
        table = self.ledger_table
        table.setRowCount(len(ALGORITHMS))
        for row, name in enumerate(ALGORITHMS):
            result = self._runs.get(name)
            faults = "\u2014" if result is None else str(result.faults)
            for column, value in enumerate((name, faults)):
                item = QTableWidgetItem(value)
                if column:
                    item.setTextAlignment(Qt.AlignCenter)
                table.setItem(row, column, item)
        self._fit_ledger()

    def _fit_ledger(self) -> None:
        """Size the ledger to its six rows and two columns exactly.

        A two-column ledger is unreadable if it scrolls (the sixth algorithm
        disappears) or if it is much wider than its content (a white gap
        beside the counts), so both dimensions are pinned to the content.
        """

        table = self.ledger_table
        table.resizeColumnsToContents()
        rows_height = table.verticalHeader().length()
        if not rows_height:
            rows_height = table.rowHeight(0) * table.rowCount()
        table.setFixedHeight(rows_height + table.horizontalHeader().height() + 4)
        columns_width = sum(
            table.columnWidth(column) for column in range(table.columnCount())
        )
        table.setFixedWidth(
            columns_width + 2 * table.frameWidth() + 2
        )

    # -------------------------------------------------------------- comparison

    def _update_comparison(self) -> None:
        table = self.comparison_table
        table.setRowCount(len(ALGORITHMS))
        for row, name in enumerate(ALGORITHMS):
            result = self._runs.get(name)
            if result is None:
                values = (name, "\u2014", "\u2014", "\u2014", "\u2014", "\u2014")
            else:
                values = (
                    name,
                    str(result.references),
                    str(result.hits),
                    str(result.faults),
                    percent(result.hit_ratio),
                    percent(result.fault_ratio),
                )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column:
                    item.setTextAlignment(Qt.AlignCenter)
                table.setItem(row, column, item)
        # Claim exactly the height the six rows need, so the table never
        # scrolls: all six algorithms stay readable at the same time.  The
        # vertical header knows the real row heights; the default section
        # size is only a guess until the rows are laid out.
        rows_height = table.verticalHeader().length()
        if not rows_height:
            rows_height = table.rowHeight(0) * table.rowCount()
        table.setFixedHeight(
            rows_height + table.horizontalHeader().height() + 4
        )
        self._update_comparison_charts()

    def _update_comparison_charts(self) -> None:
        """Rebuild the two charts; degrade to an inline note, never crash."""

        if not self._runs:
            self._set_chart_note(
                "Run an algorithm (or Run all) to populate the comparison charts."
            )
            return
        try:
            from prv.charts import (  # lazy: charts may not exist yet
                build_cumulative_faults,
                build_faults_per_algorithm,
            )
        except Exception as exc:  # pragma: no cover - charts module is optional
            self._set_chart_note(
                f"Comparison charts are unavailable ({exc.__class__.__name__}: {exc}). "
                "The comparison table and summary stay fully functional."
            )
            return
        try:
            left_figure = build_faults_per_algorithm(self._runs)
            right_figure = build_cumulative_faults(
                self._runs, playhead_step=self._step
            )
        except Exception as exc:  # never let a chart crash the app
            self._set_chart_note(
                f"Charts could not be drawn ({exc.__class__.__name__}: {exc})."
            )
            return
        self.comparison_note.setHidden(True)
        self._mount_figure(self.chart_box_left, left_figure)
        self._mount_figure(self.chart_box_right, right_figure)

    def _set_chart_note(self, message: str) -> None:
        self.comparison_note.setText(message)
        self.comparison_note.setHidden(False)
        self._mount_figure(self.chart_box_left, None)
        self._mount_figure(self.chart_box_right, None)

    def _mount_figure(self, box: QVBoxLayout, figure) -> None:
        """Replace whatever is in ``box`` with a canvas for ``figure``."""

        while box.count():
            item = box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        if figure is None:
            return
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

        canvas = FigureCanvasQTAgg(figure)
        canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        canvas.setContentsMargins(0, 0, 0, 0)
        box.addWidget(canvas, 1)

    # ----------------------------------------------------------------- console

    def _log(self, message: str) -> None:
        self.console.appendPlainText(message)

    def _log_error(self, message: str) -> None:
        self.console.appendHtml(
            f'<span style="color: {theme.CONSOLE_ERR};">{escape(message)}</span>'
        )

    # ------------------------------------------------------------------ styling

    @staticmethod
    def _set_variant(button: QPushButton, variant: str) -> None:
        button.setProperty("variant", variant)
        repolish(button)

    @staticmethod
    def _set_badge(label: QLabel, kind: str, text: str) -> None:
        label.setProperty("badge", kind)
        label.setText(text)
        repolish(label)
