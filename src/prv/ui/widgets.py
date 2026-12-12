"""Reusable themed widgets for the visualiser.

Every visual state is expressed twice: as text (meaning is never colour-only)
and as a dynamic property the theme stylesheet selects on. When a property
changes, the widget is re-polished (``style().unpolish`` / ``style().polish``)
so the QSS picks the change up immediately.
"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import prv.theme as theme


def repolish(widget: QWidget) -> None:
    """Force the stylesheet engine to re-evaluate ``widget``."""

    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def _set_property(widget: QWidget, name: str, value: object) -> bool:
    """Set a dynamic property; return True when the value actually changed."""

    if widget.property(name) == value:
        return False
    widget.setProperty(name, value)
    return True


class FrameCell(QFrame):
    """One physical-memory frame slot in the simulation grid.

    Dynamic properties consumed by the theme stylesheet:

    - ``frameState`` in ``{"empty", "past", "hit", "fault"}``
    - ``selected`` in ``{"true", "false"}`` (2px gold border)

    An additional ``evicted`` marker (not in the stylesheet) draws a dashed
    outline in ``theme.SERIES_EXTRA`` on top of the stylesheet border to mark
    the slot whose resident page was evicted on the current fault step.
    """

    def __init__(self, slot: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("frameCell")
        self._slot = int(slot)
        self.setMinimumSize(104, 86)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(2)

        self.page_label = QLabel(self)
        self.page_label.setObjectName("framePage")
        self.page_label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

        self.state_label = QLabel(self)
        self.state_label.setObjectName("frameState")
        self.state_label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

        layout.addStretch(1)
        layout.addWidget(self.page_label)
        layout.addWidget(self.state_label)
        layout.addStretch(1)

        self.set_frame(None, "empty")

    # -- introspection (used by the smoke test and the screenshot tool) -------

    @property
    def slot(self) -> int:
        """0-based slot index of this frame."""

        return self._slot

    @property
    def frame_state(self) -> str:
        return str(self.property("frameState") or "empty")

    @property
    def is_selected(self) -> bool:
        return self.property("selected") == "true"

    @property
    def page_text(self) -> str:
        return self.page_label.text()

    @property
    def state_text(self) -> str:
        return self.state_label.text()

    # -- state ----------------------------------------------------------------

    def set_frame(
        self,
        page: Optional[int],
        state: str,
        *,
        selected: bool = False,
        evicted: bool = False,
    ) -> None:
        """Render one slot: ``state`` in {empty, past, hit, fault}."""

        dirty = False
        dirty |= _set_property(self, "frameState", state)
        dirty |= _set_property(self, "selected", "true" if selected else "false")
        dirty |= _set_property(self, "evicted", "true" if evicted else "false")

        page_text = "\u2014" if page is None else str(page)
        if self.page_label.text() != page_text:
            self.page_label.setText(page_text)

        if state == "hit":
            state_text = "\u2713 HIT"
        elif state == "fault":
            # On a fault that evicted a page, this frame is also the frame the
            # page was evicted from, so the cell says so in words: the dashed
            # outline is a second cue, never the only one.
            state_text = (
                "\u2715 FAULT \u00b7 EVICTED" if evicted else "\u2715 FAULT"
            )
        elif state == "empty":
            state_text = "empty"
        else:
            state_text = "resident"
        if self.state_label.text() != state_text:
            self.state_label.setText(state_text)

        if dirty:
            repolish(self)
            repolish(self.page_label)
            repolish(self.state_label)
            self.update()

    # -- painting -------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        if self.property("evicted") != "true":
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(theme.SERIES_EXTRA))
        pen.setWidth(2)
        pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawRoundedRect(self.rect().adjusted(4, 4, -5, -5), 8, 8)
        painter.end()


class StepChip(QPushButton):
    """A checkable 26x26 chip representing one step of the trace."""

    def __init__(self, step_number: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(str(step_number), parent)
        self.setObjectName("stepChip")
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"Go to step {step_number}")

    @property
    def step_number(self) -> int:
        return int(self.text())


class MessageBadge(QLabel):
    """A wrapping notice pill that is always as tall as its text needs.

    Qt's stylesheet-aware size hint for a word-wrapped ``QLabel`` ignores the
    wrapped height: a layout gives the label a single line and clips the rest
    of the text, so a two-line notice loses its second line.  This class pins
    its own height to the height-for-width at its current width and re-pins it
    whenever the text or the width changes, so the pill always matches its
    content.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._refitting = False

    def set_message(self, message: str) -> None:
        """Replace the message; an empty message hides the badge."""

        self.setText(message)
        self.setVisible(bool(message))
        self._refit()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._refit()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        self._refit()

    def _refit(self) -> None:
        if self._refitting or not self.text():
            return
        width = self.width()
        # Before the first layout a widget has Qt's default 100 px width, so
        # wrapping at that width would pin the badge to the wrong height.
        # Fall back to the label's own hint width until the layout is real.
        if width <= 120:
            width = max(self.sizeHint().width(), 200)
        needed = self.heightForWidth(width)
        if needed > 0 and needed != self.height():
            self._refitting = True
            try:
                self.setFixedHeight(needed)
            finally:
                self._refitting = False


class StatCell(QFrame):
    """A summary statistic tile (``statValue`` over ``statName``)."""

    def __init__(self, name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCell")
        self._name = name

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)

        self.value_label = QLabel(self)
        self.value_label.setObjectName("statValue")
        self.value_label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.name_label = QLabel(name, self)
        self.name_label.setObjectName("statName")
        self.name_label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

        layout.addWidget(self.value_label)
        layout.addWidget(self.name_label)
        self.set_value("\u2014")

    @property
    def stat_name(self) -> str:
        return self._name

    @property
    def value_text(self) -> str:
        return self.value_label.text()

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)
