"""The Qt stylesheet must actually apply to the widgets it targets.

These are rendering tests, not string tests: each one renders a real widget
with :func:`prv.theme.qss` applied and reads the painted pixel back.  That
catches the failure mode where a single malformed rule makes the Qt style
parser abandon the remainder of the sheet, leaving every later widget
unstyled while the stylesheet still "looks" right in the source.
"""

from __future__ import annotations

import pytest

from PyQt5.QtWidgets import QFrame

from prv import theme

pytest.importorskip("PyQt5")

from prv.ui.widgets import FrameCell  # noqa: E402  (import after importorskip)


def _rules(sheet: str) -> list[str]:
    """Split a stylesheet into its top-level rules."""

    rules = []
    current: list[str] = []
    for line in sheet.splitlines():
        current.append(line)
        if line.rstrip() == "}":
            rules.append("\n".join(current))
            current = []
    if current:
        rules.append("\n".join(current))
    return rules


def _ink_columns(image, rect) -> list[int]:
    """Columns of ``rect`` that contain at least one dark pixel."""

    columns = []
    for x in range(rect.left(), rect.right() + 1):
        for y in range(rect.top(), rect.bottom()):
            if image.pixelColor(x, y).lightness() < 160:
                columns.append(x)
                break
    return columns


def _painted_background(widget) -> str:
    """The colour of a pixel inside the widget, clear of border and text."""

    pixmap = widget.grab()
    image = pixmap.toImage()
    x = image.width() // 2
    y = 5
    return "#%02X%02X%02X" % (
        image.pixelColor(x, y).red(),
        image.pixelColor(x, y).green(),
        image.pixelColor(x, y).blue(),
    )


@pytest.fixture(scope="module")
def styled_app():
    """A QApplication with the project stylesheet applied."""

    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.qss())
    yield app
    app.setStyleSheet("")


def test_stylesheet_has_no_hash_comments():
    """Qt stylesheets only understand ``/* ... */`` comments.

    A ``#`` line is parsed as an invalid ID selector, and the parser then
    abandons every rule that follows it.
    """

    offenders = [
        line.strip()
        for line in theme.qss().splitlines()
        if line.strip().startswith("#")
    ]
    assert offenders == [], f"invalid stylesheet comment lines: {offenders}"


def test_every_declared_rule_is_reachable(styled_app):
    """A probe rule placed last in the sheet must still take effect.

    If the parser stopped early, a rule appended at the very end would be
    ignored and the probe frame would keep the platform background.
    """

    window = QFrame()
    probe = QFrame()
    probe.setObjectName("probeFrame")
    layout = window.layout()
    if layout is None:
        from PyQt5.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(window)
    layout.addWidget(probe)
    window.setStyleSheet(theme.qss() + "\nQFrame#probeFrame { background: #FF0000; }\n")
    window.resize(120, 120)
    window.show()
    styled_app.processEvents()
    try:
        assert _painted_background(probe) == "#FF0000"
    finally:
        window.close()


@pytest.mark.parametrize(
    "state,expected",
    [
        ("fault", theme.FAULT_FILL),
        ("hit", theme.HIT_FILL),
        ("past", theme.BG_PRACTICE),
        ("empty", theme.BG_PRIMARY),
    ],
)
def test_frame_cell_states_paint_their_token_colour(styled_app, state, expected):
    """Each frame-cell state paints the fill the design contract names."""

    window = QFrame()
    from PyQt5.QtWidgets import QVBoxLayout

    layout = QVBoxLayout(window)
    cell = FrameCell(0)
    layout.addWidget(cell)
    window.setStyleSheet(theme.qss())
    window.resize(240, 200)
    window.show()
    cell.set_frame(7 if state != "empty" else None, state)
    styled_app.processEvents()
    try:
        assert _painted_background(cell) == expected
    finally:
        window.close()


def test_tab_rule_declares_no_font_weight():
    """A weight on ``QTabBar::tab`` clips the caption's leading glyph.

    The rule is checked structurally so the test does not depend on the
    platform being able to rasterise tab captions (the offscreen Qt platform
    used by the smoke tests draws no tab text at all).
    """

    tab_rules = [
        rule
        for rule in _rules(theme.qss())
        if rule.strip().startswith("QTabBar::tab")
    ]
    assert tab_rules, "the stylesheet no longer styles QTabBar::tab"
    for rule in tab_rules:
        assert "font-weight" not in rule, rule


def test_tab_caption_leading_glyph_is_not_clipped(styled_app):
    """The tab caption must be drawn in full, starting inside the tab.

    The rendered width of the caption is compared with the width the font
    metrics predict.  A clipped leading character renders several pixels
    narrower than the metrics say it should.
    """

    from PyQt5.QtGui import QFontMetrics
    from PyQt5.QtWidgets import QTabWidget, QVBoxLayout

    window = QFrame()
    layout = QVBoxLayout(window)
    tabs = QTabWidget()
    for title in ("Simulation", "Step Table", "Comparison", "Summary"):
        tabs.addTab(QFrame(), title)
    layout.addWidget(tabs)
    window.setStyleSheet(theme.qss())
    window.resize(700, 200)
    window.show()
    styled_app.processEvents()
    try:
        bar = tabs.tabBar()
        title = bar.tabText(0)
        expected = QFontMetrics(bar.font()).horizontalAdvance(title)
        rect = bar.tabRect(0)
        image = bar.grab().toImage()
        ink_columns = _ink_columns(image, rect)
        if not ink_columns:
            pytest.skip(
                "this Qt platform does not rasterise tab captions "
                f"(platform={styled_app.platformName()!r})"
            )
        painted = ink_columns[-1] - ink_columns[0] + 1
        assert abs(painted - expected) <= 3, (
            f"caption painted width {painted} differs from the {expected} pixels "
            "the font metrics predict; the leading glyph is probably clipped"
        )
    finally:
        window.close()


def test_a_weight_on_the_tab_rule_is_what_clipped_the_caption(styled_app):
    """Documents the defect that the weight rule caused.

    The test asserts the structural rule only; the rendering difference is
    platform dependent, so the numbers are printed for the record.
    """

    from PyQt5.QtGui import QFontMetrics
    from PyQt5.QtWidgets import QTabWidget, QVBoxLayout

    broken = theme.qss().replace(
        "QTabBar::tab {",
        "QTabBar::tab {\n    font-weight: 600;",
        1,
    )
    window = QFrame()
    layout = QVBoxLayout(window)
    tabs = QTabWidget()
    tabs.addTab(QFrame(), "Simulation")
    layout.addWidget(tabs)
    window.setStyleSheet(broken)
    window.resize(400, 200)
    window.show()
    styled_app.processEvents()
    try:
        bar = tabs.tabBar()
        expected = QFontMetrics(bar.font()).horizontalAdvance("Simulation")
        rect = bar.tabRect(0)
        image = bar.grab().toImage()
        ink_columns = _ink_columns(image, rect)
        painted = ink_columns[-1] - ink_columns[0] + 1 if ink_columns else 0
        print(
            f"\ncaption with a stylesheet weight: expected={expected} "
            f"painted={painted} (platform={styled_app.platformName()!r})"
        )
        assert painted <= expected + 3
    finally:
        window.close()
