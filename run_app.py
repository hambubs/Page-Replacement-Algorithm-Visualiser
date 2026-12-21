"""Launch the Page Replacement Algorithm Visualiser.

Usage, from the repository root::

    python run_app.py
"""

from __future__ import annotations

import sys

from PyQt5.QtWidgets import QApplication  # noqa: E402  (sys.path set up first)

import theme as theme  # noqa: E402
from main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Page Replacement Algorithm Visualiser")
    app.setStyleSheet(theme.qss())

    window = MainWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
