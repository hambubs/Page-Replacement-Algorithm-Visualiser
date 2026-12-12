"""Tests for the evidence tools that back the report's claims.

The report states that the screenshots show what it says they show and that
the document matches the code.  These tests run the two verification tools
in the repository, so a claim in the report cannot silently drift away from
the artefacts it describes.

They are skipped when the artefacts are not present (a fresh clone without
the built evidence), and they fail when an artefact contradicts the report.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
SCREENSHOTS = ROOT / "artifacts" / "screenshots"
REPORT = (
    ROOT
    / "artifacts"
    / "reports"
    / "Page_Replacement_Algorithm_Visualiser_Report.docx"
)


def run_tool(name: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOLS / name)],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


@pytest.mark.skipif(
    not (SCREENSHOTS / "01_launch_empty.png").is_file(),
    reason="screenshots not built",
)
def test_screenshots_match_the_claims_the_report_makes():
    result = run_tool("verify_screenshots.py")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: all checks passed" in result.stdout
    # The thirteen-row and six-row claims are the ones the report makes.
    assert "13 evenly spaced text rows" in result.stdout
    assert "6 evenly spaced text rows" in result.stdout
    assert "6 evenly spaced text rows in the ledger" in result.stdout


@pytest.mark.skipif(not REPORT.is_file(), reason="report not built")
def test_report_matches_the_code_and_the_artefacts():
    result = run_tool("verify_report.py")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: all checks passed" in result.stdout
    assert "embedded media files: 11" in result.stdout
    # The claims the report makes about its own verification must really run.
    assert "test-case rows checked against expected_faults.csv and the engine: 30" in result.stdout
    assert "figure captions in reading order: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]" in result.stdout
    assert "viva questions: stated 24, counted 24" in result.stdout


def test_figure_numbering_check_rejects_out_of_order_captions():
    """The figure check must bite, not merely print the numbers."""

    from docx import Document

    sys.path.insert(0, str(ROOT / "tools"))
    import verify_report

    document = Document()
    document.add_paragraph("Figure 2: captioned second, numbered first")
    document.add_paragraph("Figure 1: captioned first, numbered second")
    failures: list = []
    verify_report.check_figure_numbering(document, failures)
    assert failures, "out-of-sequence figure captions must be a failure"


def test_viva_count_check_rejects_a_wrong_stated_count():
    """A stated question count that disagrees with the appendix must fail."""

    from docx import Document

    sys.path.insert(0, str(ROOT / "tools"))
    import verify_report

    document = Document()
    document.add_paragraph("15 questions grouped by topic.")
    document.add_paragraph("Q: the only question actually present?")
    document.add_paragraph("A: yes.")
    failures: list = []
    verify_report.check_viva_count(document, failures)
    assert failures, "a wrong stated question count must be a failure"


@pytest.mark.skipif(
    not (ROOT / "artifacts" / "matlab_run.log").is_file(),
    reason="MATLAB log not present",
)
def test_matlab_log_is_read_at_the_encoding_matlab_actually_wrote():
    """MATLAB writes UTF-16 on Windows; the report must decode that.

    Reading the log as UTF-8 yields mojibake and every lookup fails
    silently, so the report would claim the version was "not recorded"
    while the log plainly holds it.
    """

    sys.path.insert(0, str(ROOT / "src"))
    from prv.report.docx_report import (
        _read_matlab_log_paths,
        _read_matlab_version,
    )

    raw = (ROOT / "artifacts" / "matlab_run.log").read_bytes()
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
    text = raw.decode(encoding)
    assert "MATLAB version:" in text

    version = _read_matlab_version(ROOT)
    assert version, "the MATLAB version could not be read from the log"
    script_path, output_path = _read_matlab_log_paths(ROOT)
    assert script_path and "matlab_oracle" in script_path
    assert output_path and "matlab_oracle.csv" in output_path


@pytest.mark.skipif(not REPORT.is_file(), reason="report not built")
def test_report_states_the_current_test_count():
    """The count in the report must be the count the suite actually collects.

    A report that quotes a stale test count is exactly the kind of claim a
    marker checks, so the number is compared against a fresh collection.
    """

    sys.path.insert(0, str(ROOT / "src"))
    from prv.report.docx_report import PYTEST_SUMMARY

    collection = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    match = re.search(r"(\d+) tests? collected", collection.stdout)
    assert match, collection.stdout[-2000:]
    collected = int(match.group(1))

    stated_passed, stated_skipped = (
        int(value) for value in re.findall(r"\d+", PYTEST_SUMMARY)[:2]
    )
    assert stated_passed + stated_skipped == collected, (
        f"the report says {PYTEST_SUMMARY!r} but the suite collects "
        f"{collected} tests"
    )
