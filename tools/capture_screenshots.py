"""Capture the six evidence screenshots from the running application.

Run from the repository root::

    python tools/capture_screenshots.py

The tool launches the real window, drives it through its public API, and saves
PNGs to ``artifacts/screenshots/`` by rendering the widget tree itself with
``QWidget.grab()``. That is immune to window occlusion and screen scaling and
performs no screen access at all. Each capture is chained via QTimer and the
whole session sits under a watchdog, so a failure prints a clear message and
exits instead of hanging.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

import prv.theme as theme  # noqa: E402
from prv.ui.main_window import STAT_NAMES, MainWindow  # noqa: E402

OUTPUT_DIR = ROOT / "artifacts" / "screenshots"
REFERENCE = "7 0 1 2 0 3 0 4 2 3 0 3 2"
INVALID_REFERENCE = "7 x 1"
WATCHDOG_MS = 90_000

#: Capture size. 1280 x 1000 is tall enough for the Step Table to show all
#: thirteen rows of the textbook trace and for the Comparison tab to show
#: both charts and all six algorithm rows at once, with no scrolling.
WINDOW_SIZE = (1280, 1000)

# (filename, settle delay after the action in ms, action, visibility check)
SequenceStep = Tuple[
    str,
    int,
    Optional[Callable[[MainWindow], None]],
    Optional[Callable[[MainWindow], None]],
]


def assert_inside_window(window: MainWindow, widget, label: str) -> None:
    """Fail the capture if a widget the report describes is clipped or hidden.

    A screenshot can only be evidence for a widget that is actually inside the
    captured rectangle, so this is asserted at capture time rather than claimed.
    """

    if widget is None or widget.isHidden():
        raise AssertionError(f"{label}: hidden or missing")
    rect = widget.rect()
    rect.moveTo(widget.mapTo(window, rect.topLeft()))
    if not window.rect().contains(rect):
        raise AssertionError(
            f"{label}: rectangle {rect} is not wholly inside the window "
            f"{window.rect()}"
        )
    if rect.width() < 40 or rect.height() < 40:
        raise AssertionError(f"{label}: collapsed to {rect.size()}")


def check_comparison(window: MainWindow) -> None:
    for label, box in (
        ("left comparison chart", window.chart_box_left),
        ("right comparison chart", window.chart_box_right),
    ):
        if box.count() != 1:
            raise AssertionError(f"{label}: {box.count()} canvases, expected 1")
        assert_inside_window(window, box.itemAt(0).widget(), label)
    print("  checked: both comparison charts visible and wholly inside the window")


def check_summary(window: MainWindow) -> None:
    for name in STAT_NAMES:
        assert_inside_window(window, window.stat_cells[name], f"stat tile {name!r}")
    print(
        f"  checked: all {len(STAT_NAMES)} statistic tiles visible and wholly "
        "inside the window"
    )


def grab_window(window: MainWindow, path: Path) -> Path:
    """Render the widget tree itself and save the full window as a PNG.

    ``QWidget.grab()`` paints the widget and every child into a pixmap, so the
    result never contains anything outside the application window and is not
    affected by overlapping windows or display scaling.
    """

    for _ in range(4):
        QApplication.processEvents()
    pixmap = window.grab()
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(path), "PNG")
    return path


def show_simulation_tab(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(0)


def show_fault_step(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(0)
    window.set_reference_text(REFERENCE)
    window.run_selected()
    # Step 4: page 2 faults and evicts page 7 from frame 1, so the grid shows
    # 2 / 0 / 1 with the FAULT cell, its dashed eviction outline and the gold
    # selected border all visible.
    window.select_step(4)


def show_step_table(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(1)


def show_comparison(window: MainWindow) -> None:
    window.run_all_algorithms()
    window.tabs.setCurrentIndex(2)


def show_summary(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(3)


def show_invalid_input(window: MainWindow) -> None:
    window.tabs.setCurrentIndex(0)
    window.set_reference_text(INVALID_REFERENCE)  # letters -> warn badge


SEQUENCE: Tuple[SequenceStep, ...] = (
    ("01_launch_empty.png", 600, show_simulation_tab, None),
    ("02_simulation_fault_step.png", 400, show_fault_step, None),
    ("03_step_table.png", 300, show_step_table, None),
    ("04_comparison_charts.png", 700, show_comparison, check_comparison),
    ("05_summary_console.png", 300, show_summary, check_summary),
    ("06_invalid_input.png", 300, show_invalid_input, None),
)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Page Replacement Algorithm Visualiser")
    app.setStyleSheet(theme.qss())

    window = MainWindow()
    window.resize(*WINDOW_SIZE)
    window.show()

    captured: List[Tuple[str, Path]] = []
    failures: List[str] = []

    def on_watchdog() -> None:
        failures.append(f"watchdog: capture exceeded {WATCHDOG_MS // 1000}s")
        print("capture timed out", file=sys.stderr)
        app.exit(1)

    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(on_watchdog)
    watchdog.start(WATCHDOG_MS)

    def run_step(index: int) -> None:
        if index >= len(SEQUENCE):
            app.exit(0 if not failures else 1)
            return
        name, delay, action, check = SEQUENCE[index]
        target = OUTPUT_DIR / name

        def perform() -> None:
            try:
                if action is not None:
                    action(window)
                # Settle the layout before checking geometry, exactly as the
                # grab does, so the check describes the captured pixels.
                for _ in range(4):
                    QApplication.processEvents()
                if check is not None:
                    check(window)
                path = grab_window(window, target)
                captured.append((name, path))
                print(f"captured {path.resolve()} ({path.stat().st_size} bytes)")
            except Exception as exc:  # noqa: BLE001 - report, never hang
                failures.append(f"{name}: {exc.__class__.__name__}: {exc}")
                print(
                    f"FAILED {name}: {exc.__class__.__name__}: {exc}",
                    file=sys.stderr,
                )
                app.exit(1)
                return
            QTimer.singleShot(delay, lambda: run_step(index + 1))

        QTimer.singleShot(0, perform)

    QTimer.singleShot(400, lambda: run_step(0))
    app.exec_()
    watchdog.stop()

    if failures:
        print("capture failed: " + "; ".join(failures), file=sys.stderr)
        return 1
    if len(captured) != len(SEQUENCE):
        print(
            f"capture incomplete: {len(captured)}/{len(SEQUENCE)} screenshots",
            file=sys.stderr,
        )
        return 1
    print(f"done: {len(captured)} screenshots in {OUTPUT_DIR.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - a clear message instead of a hang
        print(
            f"capture_screenshots failed: {exc.__class__.__name__}: {exc}",
            file=sys.stderr,
        )
        sys.exit(1)
