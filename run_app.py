"""Launch the Page Replacement Algorithm Visualiser.

Usage, from the repository root::

    python run_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PyQt5.QtWidgets import QApplication  # noqa: E402  (sys.path set up first)

import prv.theme as theme  # noqa: E402
from prv.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Page Replacement Algorithm Visualiser")
    app.setStyleSheet(theme.qss())

    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
