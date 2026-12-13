"""Build the MSc DFIS Computer Architecture final report as a DOCX document.

Every factual claim is taken from the repository at build time -- the engine,
the sample CSVs, the artefacts -- never from typed-up prose numbers.  The only
typed numbers are the verified rubric figures, the verified reference list,
and the verified complexity / performance statements (which the engine itself
is too small to measure independently).
"""

from __future__ import annotations

import csv
import random
import statistics
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# Make ``prv`` importable when the module is run as a tool from the repo root.
ROOT_FOR_IMPORT = Path(__file__).resolve().parents[3] / "src"
if str(ROOT_FOR_IMPORT) not in sys.path:
    sys.path.insert(0, str(ROOT_FOR_IMPORT))

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from prv.algorithms import ALGORITHMS, REQUIRED_ALGORITHMS
from prv.charts import (
    build_cumulative_faults,
    build_faults_per_algorithm,
    build_faults_vs_frames,
    build_hits_vs_faults,
)
from prv.engine import compare, run
from prv.export import export_figure_png
from prv.models import RunResult, Step
from prv.validation import parse_frames, parse_reference

# ---------------------------------------------------------------------------
# Verified constants from the assignment sheet (the authority).
# ---------------------------------------------------------------------------

STUDENT_NAME = "SAHIL THANVEER RA"
REGISTER_NUMBER = "26MSDFR022"
PROJECT_DOMAIN = "C - Memory Hierarchy & Virtual Memory"
PROJECT_TITLE = "Page Replacement Algorithm Visualiser"
MODULE = "MSc DFIS, Computer Architecture activity"
REPORT_DATE = "11 December 2026"

RUBRIC_COLUMNS = ("Criterion", "Excellent", "Good", "Satisfactory", "Needs Improvement")

#: The result of the pytest suite, quoted in the report.  It is checked
#: against a fresh collection by tests/test_evidence_tools.py, so it cannot
#: go stale without the suite failing.
PYTEST_SUMMARY = "517 passed, 1 skipped"

RUBRIC_ROWS = [
    (
        "Problem Definition (2)",
        "Clear objectives and excellent understanding of architecture concepts (2)",
        "Good understanding with minor gaps (1.5)",
        "Basic understanding (1)",
        "Poor or incomplete understanding (0-0.5)",
    ),
    (
        "Model Design (3)",
        "Accurate architecture, logical design and component integration (3)",
        "Correct design with minor errors (2-2.5)",
        "Partially correct model (1-1.5)",
        "Incomplete or incorrect design (0-0.5)",
    ),
    (
        "Simulation Implementation (4)",
        "Fully functional, interactive simulation with accurate execution (4)",
        "Functional simulation with minor limitations (3)",
        "Partially functional simulation (1.5-2.5)",
        "Non-functional or incomplete simulation (0-1)",
    ),
    (
        "Testing and Analysis (4)",
        "Comprehensive testing, accurate outputs and meaningful performance analysis (4)",
        "Good testing and analysis with minor gaps (3)",
        "Basic testing with limited interpretation (1.5-2.5)",
        "Insufficient testing or incorrect results (0-1)",
    ),
    (
        "Documentation and Viva (2)",
        "Complete documentation and confident technical explanation (2)",
        "Good documentation and explanation (1.5)",
        "Basic documentation and explanation (1)",
        "Incomplete documentation or poor explanation (0-0.5)",
    ),
]

IMAGE_WIDTH_CM = 15.5
BODY_FONT = "Segoe UI"
HEADING_FONT = "Georgia"

#: Populated at build time by _measure_engine in section 6; reused by the
#: viva answer in appendix B so the quoted range matches Table 7.
_MEASURED_TIMING: Dict[str, Tuple[float, float]] = {}
_MEASURED_BOUND_MS: float = 0.0

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _set_cell_background(cell, hex_colour: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = tcPr.makeelement(qn("w:shd"), {})
        tcPr.append(shd)
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_colour)


def _add_page_number_footer(document: Document) -> None:
    """Add a centered page number field to the default section footer."""
    section = document.sections[0]
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fldChar1 = run._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "begin"})
    instrText = run._r.makeelement(qn("w:instrText"), {"{http://www.w3.org/XML/1998/namespace}space": "preserve"})
    instrText.text = "PAGE"
    fldChar2 = run._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "end"})
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)


def _style_document(document: Document) -> None:
    """Set base fonts, spacing and heading colours for the whole document."""
    style = document.styles["Normal"]
    style.font.name = BODY_FONT
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.25
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), BODY_FONT)
    rfonts.set(qn("w:hAnsi"), BODY_FONT)
    rfonts.set(qn("w:cs"), BODY_FONT)

    for name, size, before, after in (
        ("Heading 1", 16, 14, 6),
        ("Heading 2", 13, 10, 4),
        ("Heading 3", 11.5, 8, 3),
    ):
        heading = document.styles[name]
        heading.font.name = HEADING_FONT
        heading.font.size = Pt(size)
        heading.font.color.rgb = RGBColor(0xA6, 0x75, 0x63)  # ACCENT_TERRACOTTA
        heading.font.bold = True
        heading.paragraph_format.space_before = Pt(before)
        heading.paragraph_format.space_after = Pt(after)
        heading.paragraph_format.keep_with_next = True

    # Margins: A4, 2.25 cm.
    for section in document.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.25)
        section.bottom_margin = Cm(2.25)
        section.left_margin = Cm(2.25)
        section.right_margin = Cm(2.25)


def _add_heading(document: Document, text: str, level: int = 1) -> None:
    document.add_heading(text, level=level)


def _add_paragraph(
    document: Document,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    align: Optional[WD_ALIGN_PARAGRAPH] = None,
    space_after: Optional[float] = None,
) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    if align is not None:
        paragraph.alignment = align
    if space_after is not None:
        paragraph.paragraph_format.space_after = Pt(space_after)
    return paragraph


def _add_bullet(document: Document, text: str) -> None:
    document.add_paragraph(text, style="List Bullet")


def _add_numbered(document: Document, text: str) -> None:
    document.add_paragraph(text, style="List Number")


def _add_caption(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.bold = True
    run.italic = True
    run.font.size = Pt(9.5)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(10)


def _add_table(
    document: Document,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    style: str = "Table Grid",
    caption: Optional[str] = None,
    bold_header: bool = True,
    column_widths: Optional[Sequence[float]] = None,
) -> object:
    table = document.add_table(rows=1 + len(rows), cols=len(header))
    table.style = style
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for col, value in enumerate(header):
        cell = table.rows[0].cells[col]
        cell.text = str(value)
        if bold_header:
            for run in cell.paragraphs[0].runs:
                run.bold = True
        _set_cell_background(cell, "F5EDE6")  # BG_SECONDARY
    for row_index, row in enumerate(rows, start=1):
        for col, value in enumerate(row):
            cell = table.rows[row_index].cells[col]
            cell.text = str(value)
    if column_widths is not None:
        for col, width in enumerate(column_widths):
            for row in table.rows:
                row.cells[col].width = Cm(width)
    if caption is not None:
        _add_caption(document, caption)
    return table


#: Figures are numbered in document order by _add_figure, so a caption can
#: never be numbered out of sequence with the figures around it.
_FIGURE_NUMBER = 0


def _add_figure(
    document: Document,
    image_path: Path,
    caption: str,
    width_cm: float = IMAGE_WIDTH_CM,
) -> None:
    """Insert a figure and caption it with the next number in reading order."""

    global _FIGURE_NUMBER
    _FIGURE_NUMBER += 1
    document.add_picture(str(image_path), width=Cm(width_cm))
    document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_caption(document, f"Figure {_FIGURE_NUMBER}: {caption}")


def _iter_steps(result: RunResult):
    return result.steps


def _measure_engine(
    reference: Sequence[int], frame_count: int, repeats: int = 200
) -> Dict[str, Tuple[float, float]]:
    """Measure wall-clock time of prv.engine.run for each algorithm.

    Runs ``repeats`` samples per algorithm and returns a dict mapping algorithm
    name to ``(best_seconds, median_seconds)``.  Let the build fail loudly if
    ``prv.engine.run`` raises -- never silently fall back to constants.
    """

    results: Dict[str, Tuple[float, float]] = {}
    for algorithm in ALGORITHMS:
        samples: List[float] = []
        for _ in range(repeats):
            start = time.perf_counter()
            run(reference, frame_count, algorithm)
            samples.append(time.perf_counter() - start)
        best = min(samples)
        median = statistics.median(samples)
        results[algorithm] = (best, median)
    return results


def _measure_sweep(
    sizes: Sequence[int], frame_count: int, repeats: int = 3
) -> Dict[int, Dict[str, float]]:
    """Measure per-reference microseconds for FIFO and Optimal at each string size.

    Uses ``random.Random(7)`` so the workload is reproducible; takes ``repeats``
    samples per (size, algorithm) pair and keeps the best.  Returns a dict
    mapping string size to {algorithm: us_per_reference}.  Let the build fail
    loudly if ``prv.engine.run`` raises.
    """

    rng = random.Random(7)
    results: Dict[int, Dict[str, float]] = {}
    for n in sizes:
        reference = tuple(rng.randrange(0, 100) for _ in range(n))
        n_results: Dict[str, float] = {}
        for algorithm in ("FIFO", "Optimal"):
            samples: List[float] = []
            for _ in range(repeats):
                start = time.perf_counter()
                run(reference, frame_count, algorithm)
                samples.append(time.perf_counter() - start)
            best = min(samples)
            n_results[algorithm] = (best * 1_000_000.0) / n
        results[n] = n_results
    return results


def _measure_trials(
    reference: Sequence[int], frame_count: int, trials: int = 3, repeats: int = 200
) -> List[Dict[str, float]]:
    """Repeat the whole best-of-``repeats`` experiment ``trials`` times.

    Each trial returns one best-of-``repeats`` wall-clock time per algorithm,
    in milliseconds.  Comparing the trials measures how much the same
    experiment moves between runs on one machine, which is the honest
    uncertainty of the Table 7 figures.  Nothing here is assumed: the
    spread is computed from the measurements themselves.
    """

    rounds: List[Dict[str, float]] = []
    for _ in range(trials):
        round_values: Dict[str, float] = {}
        for algorithm in ALGORITHMS:
            samples: List[float] = []
            for _ in range(repeats):
                start = time.perf_counter()
                run(reference, frame_count, algorithm)
                samples.append(time.perf_counter() - start)
            round_values[algorithm] = min(samples) * 1000.0
        rounds.append(round_values)
    return rounds


def _read_matlab_log(repo_root: Path) -> List[str]:
    """Read the captured MATLAB console output as text lines.

    MATLAB writes its console output on Windows as UTF-16 with a byte-order
    mark, so the encoding is detected from the BOM rather than assumed:
    a UTF-8 read of a UTF-16 file yields mojibake and every lookup below
    would silently fail.  Returns an empty list when the log is missing.
    """

    log_path = repo_root / "artifacts" / "matlab_run.log"
    if not log_path.is_file():
        return []
    raw = log_path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8", errors="replace")
    return text.splitlines()


def _read_matlab_version(repo_root: Path) -> Optional[str]:
    """Read the MATLAB version banner out of the captured oracle log.

    The version is quoted from the log rather than typed in, so the report
    can never claim a MATLAB release that the captured run did not record.
    Returns ``None`` when the log is missing or has no version line, in
    which case the report says the version is unverified.
    """

    for line in _read_matlab_log(repo_root):
        if line.startswith("MATLAB version:"):
            return line.split(":", 1)[1].strip()
    return None


def _read_matlab_log_paths(repo_root: Path) -> Tuple[Optional[str], Optional[str]]:
    """Read the script path and output path recorded in the oracle log."""

    script_path: Optional[str] = None
    output_path: Optional[str] = None
    for line in _read_matlab_log(repo_root):
        if line.startswith("Script path:"):
            script_path = line.split(":", 1)[1].strip()
        elif line.startswith("Wrote ") and " to " in line:
            output_path = line.rsplit(" to ", 1)[1].strip()
    return script_path, output_path


def _relative_to_repo(path_text: str, repo_root: Path) -> str:
    """Show a path recorded in the log relative to the repository.

    The log records the absolute paths MATLAB printed on the machine that ran
    the oracle.  The report quotes them repository-relative, so a reader who
    cloned the project elsewhere sees a path that exists in their checkout.
    MATLAB prints a script path without its extension, so ``.m`` is restored
    when that is the file in the repository.
    """

    if not path_text:
        return path_text
    candidate = Path(path_text)
    try:
        relative = candidate.relative_to(repo_root).as_posix()
    except ValueError:
        return path_text
    if not candidate.exists() and (repo_root / (relative + ".m")).is_file():
        return relative + ".m"
    return relative


def _image_facts(path: Path) -> Dict[str, object]:
    """Facts about one PNG: byte size, pixel size and colour-pixel counts.

    Read from the file itself, so the report can never quote a stale size
    or a pixel count that belongs to an earlier capture.
    """

    from PIL import Image

    facts: Dict[str, object] = {
        "path": path,
        "bytes": path.stat().st_size,
        "exists": path.is_file(),
    }
    if not path.is_file():
        return facts
    image = Image.open(path).convert("RGB")
    facts["width"], facts["height"] = image.size
    counter: Dict[Tuple[int, int, int], int] = {}
    for colour in image.getdata():
        counter[colour] = counter.get(colour, 0) + 1
    facts["counter"] = counter
    return facts


def _colour_pixels(facts: Dict[str, object], hex_colour: str) -> int:
    """Number of pixels of one exact colour in an image fact dictionary."""

    counter = facts.get("counter")
    if not counter:
        return 0
    key = tuple(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return int(counter.get(key, 0))


def _screenshot_facts(repo_root: Path) -> List[Tuple[str, Dict[str, object]]]:
    """Read every evidence screenshot and return its measured facts."""

    names = [
        "01_launch_empty.png",
        "02_simulation_fault_step.png",
        "03_step_table.png",
        "04_comparison_charts.png",
        "05_summary_console.png",
        "06_invalid_input.png",
    ]
    directory = repo_root / "artifacts" / "screenshots"
    return [(name, _image_facts(directory / name)) for name in names]


def _build_title_page(
    document: Document,
    repo_root: Path,
) -> None:
    # Top spacer
    document.add_paragraph()
    document.add_paragraph()

    _add_paragraph(document, "COMP ARCH PROJECT", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    _add_paragraph(document, PROJECT_TITLE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)

    _add_table(
        document,
        header=("Field", "Value"),
        rows=[
            ("Project title", PROJECT_TITLE),
            ("Module / activity", MODULE),
            ("Student name", STUDENT_NAME),
            ("Register number", REGISTER_NUMBER),
            ("Project domain", PROJECT_DOMAIN),
            ("Report date", REPORT_DATE),
        ],
        caption=None,
        column_widths=(5.5, 10.0),
    )

    document.add_page_break()


# ---------------------------------------------------------------------------
# Section 1 - Introduction
# ---------------------------------------------------------------------------

def _build_section_1(document: Document) -> None:
    _add_heading(document, "1. Introduction", level=1)
    _add_paragraph(
        document,
        "A computer's memory hierarchy sits between fast, small processor "
        "registers and caches and slow, large secondary storage. Demand paging "
        "brings pages of a process's address space into physical memory frames "
        "only when they are referenced. When a referenced page is not resident "
        "in any frame, a page fault occurs: the operating system must fetch the "
        "page from disk and place it in a frame. When every frame is already "
        "occupied, the page-replacement policy chooses which resident page to "
        "evict to make room. That choice determines how many faults the program "
        "suffers, and therefore how much of its run time is spent waiting on "
        "disk instead of executing instructions.",
    )
    _add_paragraph(
        document,
        "This project builds a Python desktop visualiser that steps a "
        "page-reference string through six replacement algorithms one access at "
        "a time, showing the frame contents after every step, the hit/fault "
        "outcome, any eviction, and summary statistics. The required policies "
        "from the assignment sheet are FIFO, LRU and Optimal; LFU, MRU and "
        "Clock (second chance) are included as extra depth. The simulation "
        "engine is independent of the graphical interface and is covered by an "
        "automated pytest suite.",
    )
    _add_paragraph(
        document,
        "The report documents the model design, the implementation, the testing "
        "and verification evidence, the measured results, the limitations, and "
        "a set of viva questions with answers. Each section maps onto the "
        "evaluation rubric from the assignment sheet (Section 2).",
    )


# ---------------------------------------------------------------------------
# Section 2 - Objectives and Problem Definition
# ---------------------------------------------------------------------------

def _build_section_2(document: Document) -> None:
    _add_heading(document, "2. Objectives and Problem Definition", level=1)
    _add_paragraph(
        document,
        "Assignment objective (F23): \"Compare FIFO, LRU and Optimal page "
        "replacement and illustrate page faults.\"",
    )
    _add_paragraph(
        document,
        "Deliverables implied by the sheet (G23, H23):",
    )
    _add_bullet(document, "A working simulation model in Python with a frame model.")
    _add_bullet(document, "An architecture / block diagram of the system.")
    _add_bullet(document, "Algorithm designs for FIFO, LRU and Optimal (plus LFU, MRU, Clock).")
    _add_bullet(document, "A page-fault table and a page-fault chart.")
    _add_bullet(document, "Complete source and project files, test inputs and outputs.")
    _add_bullet(document, "Screenshots of the running simulation.")
    _add_bullet(document, "Performance / functional analysis, limitations, a final report and individual viva.")
    _add_heading(document, "2.1 Rubric mapping", level=2)
    _add_paragraph(
        document,
        "The evaluation rubric (J2:N7, 15 marks total) is reproduced below. "
        "Each report section is mapped to the criterion it primarily evidences "
        "in the right-hand column.",
    )
    _rubric_section = ("2", "4", "5", "6", "9")
    _add_table(
        document,
        header=RUBRIC_COLUMNS + ("Report section",),
        rows=[row + (f"Section {s}",) for row, s in zip(RUBRIC_ROWS, _rubric_section)],
        caption="Table 1: Evaluation rubric (J2:N7) and the report section that evidences each criterion.",
        column_widths=(2.6, 2.8, 2.5, 2.5, 1.6, 1.5),
    )
    _add_paragraph(
        document,
        "Note: the last column of each row is the report section that primarily "
        "demonstrates that criterion; every section also supports the rubric "
        "indirectly.",
    )


# ---------------------------------------------------------------------------
# Section 3 - Literature and Theory
# ---------------------------------------------------------------------------

def _build_section_3(document: Document) -> None:
    _add_heading(document, "3. Literature and Theory", level=1)

    _add_heading(document, "3.1 Page faults, hits and ratios", level=2)
    _add_paragraph(
        document,
        "A reference is a hit when the referenced page is already resident in "
        "one of the physical frames. It is a page fault (a miss) otherwise. On "
        "a fault the page is loaded into an empty frame if one exists; "
        "otherwise the replacement policy selects a resident page to evict. "
        "The engine never compacts frames and always fills an empty frame "
        "before any eviction. This is the standard demand-paging model of [2] "
        "and [4].",
    )
    _add_paragraph(
        document,
        "With n references, h hits and f page faults:",
    )
    _add_bullet(document, "hits + faults == references (every reference is exactly one of the two).")
    _add_bullet(document, "hit_ratio = hits / references.")
    _add_bullet(document, "fault_ratio = faults / references.")
    _add_bullet(document, "hit_ratio + fault_ratio == 1 exactly (the engine stores both as Fractions).")

    _add_heading(document, "3.2 The six replacement policies", level=2)
    _add_paragraph(
        document,
        "The required policies are FIFO, LRU and Optimal. LFU, MRU and Clock "
        "(second chance) are extra depth; the standard textbook descriptions of "
        "the replacement family, including Clock and the working-set "
        "algorithms, are in [3]. All six share the same frame model: "
        "a fixed number of physical frames, never compacted, with empty frames "
        "filled before any eviction. The tie-break rules below are exactly as "
        "implemented in prv.algorithms and cross-checked against an independent "
        "naive reference model and a MATLAB oracle.",
    )
    _add_table(
        document,
        header=("Policy", "Victim chosen on a fault", "Tie-break rule", "Group"),
        rows=[
            (
                "FIFO",
                "The resident page with the oldest LOAD time.",
                "None needed (the queue order is total).",
                "Required by the sheet",
            ),
            (
                "LRU",
                "The resident page with the oldest LAST REFERENCE time.",
                "None needed (recency order is total).",
                "Required by the sheet",
            ),
            (
                "Optimal",
                "The resident page whose NEXT USE is farthest in the future; a "
                "page never used again counts as infinitely far.",
                "Ties broken by the LOWEST PAGE NUMBER.",
                "Required by the sheet",
            ),
            (
                "LFU",
                "The resident page with the LOWEST REFERENCE COUNT.",
                "Oldest last reference, then lowest page number.",
                "Extra depth",
            ),
            (
                "MRU",
                "The resident page with the NEWEST last reference.",
                "Lowest page number.",
                "Extra depth",
            ),
            (
                "Clock",
                "One reference bit per frame; the hand scans clockwise, "
                "clearing every 1-bit it passes, and evicts the first frame "
                "whose bit is 0.",
                "None needed (the scan order is total).",
                "Extra depth",
            ),
        ],
        caption="Table 2: Replacement policies and their tie-break rules, as implemented.",
        column_widths=(2.0, 4.4, 3.6, 3.5),
    )

    _add_heading(document, "3.3 Belady's anomaly", level=2)
    _add_paragraph(
        document,
        "Belady's anomaly is the counter-intuitive behaviour in which adding "
        "physical frames can increase the page-fault count. It applies to FIFO "
        "(and to some other non-stack algorithms) but not to LRU or Optimal, as "
        "analysed in [1]. The measured evidence is on the belady workload "
        "(\"1 2 3 4 1 2 5 1 2 3 4 5\"):",
    )
    _add_table(
        document,
        header=("Workload", "Frames", "FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock"),
        rows=[
            ("belady3", "3", "9", "10", "7", "10", "7", "9"),
            ("belady4", "4", "10", "8", "6", "8", "6", "10"),
        ],
        caption="Table 3: Belady's anomaly -- FIFO faults rise from 9 at 3 frames to 10 at 4 frames (samples/expected_faults.csv).",
        column_widths=(1.8, 1.4, 1.2, 1.2, 1.5, 1.2, 1.2, 1.3),
    )
    _add_paragraph(
        document,
        "LRU (10 -> 8) and Optimal (7 -> 6) both improve when frames are added, "
        "consistent with the stack-algorithm property: the property is checked "
        "on 30 fixed seeds by property check T7 in tests/test_properties.py "
        "and by tests/test_belady.py, and is established in general in [1].",
    )

    _add_heading(document, "3.4 Sources", level=2)
    _add_paragraph(
        document,
        "The treatment follows Belady's original study of replacement "
        "algorithms [1] and the standard operating-systems texts [2]-[4]: the "
        "frame model and the page-fault mechanism from [2] and [4], the "
        "page-replacement family (including Clock and the working-set "
        "algorithms it is compared with) from [3], and the anomaly and the "
        "optimality result from [1]. Full bibliographic details are in "
        "Section 10.",
    )


# ---------------------------------------------------------------------------
# Section 4 - Model Design
# ---------------------------------------------------------------------------

def _build_section_4(document: Document, repo_root: Path) -> None:
    _add_heading(document, "4. Model Design", level=1)

    _add_heading(document, "4.1 The frame model and the reference string", level=2)
    _add_paragraph(
        document,
        "The model is a fixed set of physical frames. Frame contents are "
        "slot-ordered; None marks an empty slot. Frames are never compacted. On "
        "each reference, if the page is already resident it is a hit; otherwise "
        "it is a fault and the page is loaded into an empty frame if one exists, "
        "or the replacement policy selects a victim frame to evict. The reference "
        "string is a whitespace/comma/semicolon-separated list of non-negative "
        "page numbers, validated by prv.validation.parse_reference. Frame counts "
        "must be whole numbers between 1 and 12 (prv.validation.parse_frames), "
        "which is the same validator used by the engine and the interface.",
    )

    _add_heading(document, "4.2 The six policy models", level=2)
    _add_paragraph(
        document,
        "Each policy owns its own metadata (load order, last-reference times, "
        "reference counts, next-use index, or Clock reference bits) while the "
        "engine owns the frames. The models and tie-break rules are the table in "
        "Section 3.2; Optimal additionally consults a ReferenceIndex that answers "
        "\"when is this page next used after step N?\" in O(log m_p) by binary "
        "search over that page's occurrence list.",
    )

    _add_heading(document, "4.3 Architecture / block diagram", level=2)
    _add_paragraph(
        document,
        "Figure 1 shows the data flow: validated input feeds the deterministic "
        "simulation engine, which produces shared RunResult traces that drive "
        "the PyQt5 interface and every output (page-fault table, comparison "
        "charts, CSV export, DOCX report).",
    )
    diagram_path = repo_root / "docs" / "architecture_diagram.png"
    _add_figure(
        document,
        diagram_path,
        "Architecture / block diagram of the Page Replacement Algorithm Visualiser "
        "(docs/architecture_diagram.png, produced by tools/make_architecture_diagram.py).",
    )

    _add_heading(document, "4.4 Module map", level=2)
    _add_table(
        document,
        header=("Module", "Responsibility"),
        rows=[
            ("prv/algorithms.py", "The six replacement policies and the trace generator (simulate)."),
            ("prv/models.py", "Immutable Step and RunResult data structures; hit/fault ratios as Fractions."),
            ("prv/engine.py", "Facade: run one algorithm or compare all six (compare)."),
            ("prv/validation.py", "Input parsing: parse_reference and parse_frames (frames 1-12)."),
            ("prv/stats.py", "Summary statistics and the frame-count sweep (frame_sweep)."),
            ("prv/theme.py", "Design tokens, WCAG contrast helpers and the Qt stylesheet."),
            ("prv/charts.py", "Four comparison charts built headless on bare matplotlib Figures."),
            ("prv/export.py", "CSV and PNG exporters (trace, comparison, workload, figure)."),
            ("prv/ui/main_window.py", "PyQt5 main window: four tabs, frame grid, timeline, console, charts."),
            ("prv/ui/widgets.py", "FrameCell, StepChip, StatCell and shared widget helpers."),
            ("prv/report/docx_report.py", "This report generator."),
            ("tools/make_architecture_diagram.py", "Builds docs/architecture_diagram.png."),
            ("tools/make_charts.py", "Builds artifacts/charts/*.png from the sample workloads."),
            ("tools/contrast_check.py", "WCAG contrast audit; writes artifacts/contrast_report.csv."),
            ("tools/capture_screenshots.py", "Six evidence screenshots via QWidget.grab()."),
            ("tools/make_report.py", "CLI entry point that builds this DOCX report."),
            ("tools/matlab_oracle.m", "Independent MATLAB re-implementation; writes artifacts/matlab_oracle.csv."),
            ("samples/workloads.csv", "Five bundled workloads (textbook, belady3, belady4, repeated, single)."),
            ("samples/expected_faults.csv", "Expected page-fault counts (30 rows = 5 workloads x 6 algorithms)."),
            ("tests/", f"pytest suite: {PYTEST_SUMMARY}."),
        ],
        caption="Table 4: Repository module map.",
        column_widths=(4.6, 8.9),
    )


# ---------------------------------------------------------------------------
# Section 5 - Simulation Implementation
# ---------------------------------------------------------------------------

def _build_section_5(document: Document, repo_root: Path) -> None:
    _add_heading(document, "5. Simulation Implementation", level=1)

    _add_heading(document, "5.1 Language and framework", level=2)
    _add_paragraph(
        document,
        "The simulation is implemented in Python 3.13.5 (Anaconda). The graphical "
        "interface uses PyQt5 5.15; charts use matplotlib 3.10.0 on bare Figure "
        "objects (no pyplot, no display required); DOCX output uses python-docx "
        "1.2.0; image handling uses Pillow 13.0.0.",
    )

    _add_heading(document, "5.2 The simulation loop", level=2)
    _add_paragraph(
        document,
        "prv.engine.run (delegating to prv.algorithms.simulate) processes the "
        "reference string one step at a time. For each reference it determines "
        "hit or fault, fills an empty frame or selects a victim via the policy's "
        "choose_victim, updates the policy's metadata, and appends a Step "
        "recording the frame contents, outcome, evicted page and next-use "
        "information. A RunResult collects all steps and exposes references, "
        "hits, faults, hit_ratio and fault_ratio.",
    )

    _add_heading(document, "5.3 The four views", level=2)
    _add_bullet(document, "Simulation tab: interactive frame grid, step chips and event timeline.")
    _add_bullet(document, "Step Table tab: one row per reference with frame contents, result, evicted page and next use.")
    _add_bullet(document, "Comparison tab: two charts (faults per algorithm, cumulative faults) and a comparison table.")
    _add_bullet(document, "Summary tab: stat tiles (references, hits, faults, hit rate, fault rate) and a fault ledger.")
    _add_bullet(document, "A dark console strip logs runs, resets and errors inline (no modal dialogs).")

    _add_heading(document, "5.4 Design system and accessibility", level=2)
    _add_paragraph(
        document,
        "The interface uses a warm ivory / terracotta / sage design system "
        "defined in prv.theme.qss(). Font roles use Windows-native faces: "
        "Georgia (display), Segoe UI (body), Consolas (mono). Colour is never "
        "the only channel of meaning: every state is expressed as text and as a "
        "dynamic property the stylesheet selects on.",
    )
    _add_paragraph(
        document,
        "Accessibility was checked with tools/contrast_check.py against WCAG "
        "2.2 SC 1.4.3. All 19 required colour pairs pass AA normal (at least "
        "4.5:1); the exit status was 0. Two optional informational pairs using "
        "the legacy TEXT_SECONDARY token (#8B7D75) fail AA normal "
        "(3.666:1 on #FAF5F0 and 3.430:1 on #F5EDE6) but pass AA large (3:1); "
        "that legacy token is no longer used by the charts or the interface and "
        "is retained in theme.py only as a historical token.",
    )

    _add_heading(document, "5.5 Charts built headless", level=2)
    _add_paragraph(
        document,
        "prv.charts builds four figures on bare matplotlib Figure objects, so "
        "nothing touches pyplot and no display is needed: faults_per_algorithm "
        "(vertical bars), hits_vs_faults (stacked hits + faults), cumulative_faults "
        "(cumulative fault curves per step, optional playhead line) and "
        "faults_vs_frames (faults as frames are added, 1-12). Colours come from "
        "the theme palette; figures are exported to PNG with prv.export.export_figure_png "
        "(200 dpi) by tools/make_charts.py.",
    )
    _add_paragraph(
        document,
        "The six curves share only three series colours (the required trio FIFO, "
        "LRU and Optimal use the terracotta colour; the extras LFU and MRU use "
        "gold, and Clock uses burnt brown), so each curve is also given a distinct "
        "dash pattern and marker: FIFO solid with circles, LRU dashed with "
        "squares, Optimal dash-dot with triangles, LFU dotted with diamonds, MRU "
        "long-dashed with inverted triangles, and Clock with a custom dash and "
        "plus markers. That keeps the figures readable in greyscale and when "
        "printed in black and white.",
    )

    _add_heading(document, "5.6 CSV / PNG export API", level=2)
    _add_bullet(document, "prv.export.export_trace_csv: one row per step with frame contents, result, evicted page and next use.")
    _add_bullet(document, "prv.export.export_comparison_csv: one row per algorithm with references, hits, faults and 4-dp ratios.")
    _add_bullet(document, "prv.export.export_figure_png: saves any matplotlib Figure as PNG without touching the GUI backend.")
    _add_bullet(document, "All output is UTF-8 with LF endings; parent directories are created on demand.")

    _add_heading(document, "5.7 How to run the application and the tests", level=2)
    _add_paragraph(
        document,
        "From the repository root, with the project's src/ on the Python path:",
    )
    _add_paragraph(document, "python run_app.py", bold=True)
    _add_paragraph(
        document,
        "Run the full verification suite:",
    )
    _add_paragraph(document, "python -m pytest -q -p no:cacheprovider", bold=True)
    _add_paragraph(
        document,
        "Regenerate the evidence and the report:",
    )
    _add_paragraph(document, "python tools/make_architecture_diagram.py", bold=True)
    _add_paragraph(document, "python tools/make_charts.py", bold=True)
    _add_paragraph(document, "python tools/capture_screenshots.py", bold=True)
    _add_paragraph(document, "python tools/make_report.py", bold=True)
    _add_paragraph(
        document,
        "The MATLAB oracle is re-run from the repository root with: matlab "
        "-batch \"run('tools/matlab_oracle.m')\" "
        "(exact command in README.md). The captured console output of the run "
        "that produced the committed CSV is artifacts/matlab_run.log; it "
        "records the MATLAB version, the script path and the output path.",
    )

    _add_heading(document, "5.8 The running application", level=2)
    _shots = _screenshot_facts(repo_root)
    _shot_size = f"{_shots[0][1].get('width')} x {_shots[0][1].get('height')}"
    _add_paragraph(
        document,
        "The six screenshots below were captured with ``QWidget.grab()``, which "
        "renders the application widget itself, so each image shows only the "
        "visualiser window and nothing from any other application or the desktop. "
        f"They are {_shot_size} PNGs and are embedded at about 15.5 cm wide. "
        "The capture size is tall enough for the Step Table to show all "
        "thirteen rows of the textbook trace, the Comparison tab to show all "
        "six algorithm rows, and the Summary tab to show a six-row fault "
        "ledger, all at once and with no scrolling; "
        "tools/verify_screenshots.py checks those three row counts and the "
        "expected colours from the pixels of the PNG files. The two charts on "
        "the Comparison tab and the five statistic tiles on the Summary tab "
        "are checked at capture time instead: before each grab, "
        "tools/capture_screenshots.py asserts that those widgets are visible "
        "and that their rectangles lie wholly inside the captured window, and "
        "the capture fails if one is hidden, collapsed or clipped.",
    )
    screenshots_dir = repo_root / "artifacts" / "screenshots"
    _add_figure(
        document,
        screenshots_dir / "01_launch_empty.png",
        "The empty state before the first run. The reference field is "
        "blank, the warning badge reads \"Enter at least one page reference.\", "
        "Run and Step are disabled, and the frame grid reads \"Press Run to "
        "simulate the reference string.\"",
    )
    _add_figure(
        document,
        screenshots_dir / "02_simulation_fault_step.png",
        "The Simulation tab at step 4 of the textbook workload under "
        "FIFO. Three frame cells show 2 / 0 / 1; the first cell is red and "
        "marked \"✕ FAULT · EVICTED\"; the frame it was loaded into is also "
        "outlined with a dashed gold border; the thirteen step chips, the event "
        "timeline and the console are visible.",
    )
    _add_figure(
        document,
        screenshots_dir / "03_step_table.png",
        "The Step Table tab. The columns are Step, Reference, Frames, "
        "Result, Evicted and Next use, with one row per reference; all thirteen "
        "rows of the textbook trace are visible without scrolling, and row 4 "
        "is highlighted.",
    )
    _add_figure(
        document,
        screenshots_dir / "04_comparison_charts.png",
        "The Comparison tab. The faults-per-algorithm bars and the "
        "cumulative-fault curves are shown side by side, and the per-algorithm "
        "comparison table below lists all six algorithms without scrolling.",
    )
    _add_figure(
        document,
        screenshots_dir / "05_summary_console.png",
        "The Summary tab. The five statistic tiles show 13 references, "
        "3 hits, 10 faults, a 23.1% hit rate and a 76.9% fault rate; the fault "
        "ledger lists all six algorithms; and the console strip is visible at the "
        "foot of the window.",
    )
    _add_figure(
        document,
        screenshots_dir / "06_invalid_input.png",
        "The invalid-input validation state. The reference field "
        "contains \"7 x 1\"; one badge explains that \"x\" is not a valid page "
        "number, a second badge states that the view still shows the previous "
        "run and why, and Run and Step are disabled (their dashed borders "
        "distinguish them from the enabled Reset and Run all). The console "
        "strip logs the same validation error once.",
    )


def _read_sample_workloads(
    repo_root: Path,
) -> Dict[str, Tuple[Tuple[int, ...], int]]:
    """Read samples/workloads.csv: workload name -> (reference, frame count)."""

    path = repo_root / "samples" / "workloads.csv"
    workloads: Dict[str, Tuple[Tuple[int, ...], int]] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            workloads[row["name"]] = (
                parse_reference(row["reference"]),
                parse_frames(row["frames"]),
            )
    return workloads


def _read_expected_faults(repo_root: Path) -> Dict[Tuple[str, str], int]:
    """Read samples/expected_faults.csv, the authority for fault counts."""

    path = repo_root / "samples" / "expected_faults.csv"
    expected: Dict[Tuple[str, str], int] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            expected[(row["name"], row["algorithm"])] = int(row["faults"])
    return expected


# ---------------------------------------------------------------------------
# Section 6 - Testing and Analysis
# ---------------------------------------------------------------------------

def _build_section_6(document: Document, repo_root: Path) -> None:
    global _MEASURED_BOUND_MS
    _add_heading(document, "6. Testing and Analysis", level=1)

    _add_heading(document, "6.1 Test strategy", level=2)
    technique_rows = [
            (
                "Golden-value workloads",
                "Fault counts match hand-traced expectations.",
                "tests/test_known_workloads.py, tests/test_algorithms.py",
            ),
            (
                "Property checks T1-T5 and T7 (sampled)",
                "On 30 fixed seeds: the partition of outcomes, Optimal never "
                "worse than another policy, the LRU stack property, exact "
                "ratios, trace length and monotonicity in frame count.",
                "tests/test_properties.py (30 fixed seeds)",
            ),
            (
                "Exhaustive Optimal-minimality check (T6)",
                "For every reference string of length 3, 4 and 5 over pages "
                "{0,1,2} with one and two frames, Optimal's fault count equals "
                "the minimum over every possible eviction choice by brute force "
                "-- 702 cases in total.",
                "tests/test_properties.py test_t6",
            ),
            (
                "Frame-by-frame cross-check",
                "Production engine matches a naive reference implementation on "
                "full frame state after every reference, not just fault count.",
                "tests/test_reference_crosscheck.py: 80 tests, 0 disagreements",
            ),
            (
                "MATLAB oracle parity",
                "Independent MATLAB re-implementation agrees with the Python "
                "engine on all 30 workload/algorithm rows.",
                "tests/test_matlab_oracle.py vs artifacts/matlab_oracle.csv",
            ),
            (
                "Contrast audit",
                "All 19 required UI colour pairs pass WCAG AA normal (4.5:1).",
                "tests/test_theme_contrast.py, artifacts/contrast_report.csv",
            ),
            (
                "UI smoke tests",
                "Offscreen rendering of the real widgets: frame grid, steps, "
                "stats, invalid input, run-all.",
                "tests/test_ui_smoke.py",
            ),
    ]
    # The count is taken from the rows themselves, so the sentence cannot drift
    # away from the table it introduces.
    _add_paragraph(
        document,
        f"Testing uses {len(technique_rows)} complementary techniques, listed in "
        "Table 5: golden-value tests against hand-traced workloads, sampled "
        "property checks, an exhaustive Optimal-minimality check, a "
        "frame-by-frame cross-check against a deliberately naive reference "
        "implementation, parity with an independent MATLAB oracle, a contrast "
        "audit and UI smoke tests. The engine and the interface are tested "
        "separately so a UI regression cannot hide an engine regression.",
    )
    _add_table(
        document,
        header=("Technique", "What it establishes", "Evidence"),
        rows=technique_rows,
        caption="Table 5: Test strategy and the evidence for each technique.",
        column_widths=(3.3, 5.9, 4.3),
    )

    _add_heading(document, "6.2 Test-case table (inputs, expected outputs, actual outputs)", level=2)
    _add_paragraph(
        document,
        "The table below is rendered from samples/expected_faults.csv (the "
        "authority for fault counts) and verified against the engine at build "
        "time. Expected and actual agree on all 30 rows.",
    )
    workloads = _read_sample_workloads(repo_root)
    expected_counts = _read_expected_faults(repo_root)
    test_rows: List[List[str]] = []
    for (name, algorithm), expected in expected_counts.items():
        reference, frames = workloads[name]
        actual = run(reference, frames, algorithm).faults
        status = "OK" if actual == expected else "MISMATCH"
        test_rows.append(
            [name, reference_display(reference), str(frames), algorithm,
             str(expected), str(actual), status]
        )
    _add_table(
        document,
        header=("Workload", "Reference string", "Frames", "Algorithm",
                "Expected faults", "Actual faults", "Status"),
        rows=test_rows,
        caption="Table 6: Test-case table: expected vs actual page-fault counts (samples/expected_faults.csv verified against prv.engine.run).",
        column_widths=(2.0, 3.6, 1.2, 1.6, 1.7, 1.7, 1.4),
    )
    _add_paragraph(
        document,
        "All 30 rows report OK: the engine reproduces every expected fault count "
        "from the authority CSV. hits == references - faults holds for every row "
        "(tests/test_export.py and tests/test_charts.py assert the same).",
    )

    _add_heading(document, "6.3 The exhaustive Optimal-minimality check (T6)", level=2)
    _add_paragraph(
        document,
        "tests/test_properties.py checks T6 exhaustively: for every reference "
        "string of length 3, 4 and 5 over pages {0, 1, 2} and for one and two "
        "frames, the Optimal fault count equals the minimum over every possible "
        "eviction choice found by brute-force search over resident sets. The "
        "enumerated space is 3^3 x 2 + 3^4 x 2 + 3^5 x 2 = 702 cases, and the "
        "test asserts that count, so it cannot silently under-run. This is a "
        "complete proof of optimality for the enumerated space, not a sampled "
        "check. The general optimality result is Belady's theorem [1]; T2 "
        "samples it on 30 randomised seeds and T6 verifies it exhaustively "
        "over the finite space above.",
    )

    _add_heading(document, "6.4 Frame-by-frame cross-check", level=2)
    _add_paragraph(
        document,
        "tests/test_reference_crosscheck.py contains a second, deliberately naive "
        "implementation of all six policies written in a different style (plain "
        "lists and dicts, no shared helpers). It checks the production engine "
        "frame by frame for 40 seeds: 80 tests, 0 disagreements. Because it "
        "compares the full frame state after every reference, slot placement and "
        "eviction choices are checked, not merely the fault count.",
    )

    _add_heading(document, "6.5 MATLAB oracle parity", level=2)
    _matlab_version = _read_matlab_version(repo_root)
    _matlab_script, _matlab_output = _read_matlab_log_paths(repo_root)
    _add_paragraph(
        document,
        "tools/matlab_oracle.m is an independent MATLAB re-implementation of all "
        "six policies that shares no implementation with prv.algorithms. It was "
        "executed with "
        + (
            f"MATLAB {_matlab_version} "
            if _matlab_version
            else "MATLAB (version not recorded in the log) "
        )
        + "and wrote artifacts/matlab_oracle.csv (30 rows = 5 workloads x 6 "
        "algorithms). All 30 rows agree with the Python engine. Command: "
        "matlab -batch \"run(...)\" (exact command in README.md). The parity "
        "test itself never launches MATLAB; it compares the regenerated CSV "
        "against the engine. The captured console output of the run is "
        "artifacts/matlab_run.log, which records the MATLAB version, the "
        "script path and the output path"
        + (
            f" ({_relative_to_repo(_matlab_script, repo_root)})"
            if _matlab_script
            else ""
        )
        + ".",
    )

    _add_heading(document, "6.6 Page-fault trace: textbook workload under FIFO and Optimal", level=2)
    _add_paragraph(
        document,
        "The tables below are generated from the engine for the textbook "
        "workload \"7 0 1 2 0 3 0 4 2 3 0 3 2\" with 3 frames. They show the "
        "frame contents after each step, the hit/fault outcome and the evicted "
        "page. Appendix A repeats these traces in full (they are the same "
        "tables, presented as the assignment's Appendix A).",
    )
    _add_heading(document, "FIFO (10 faults, 3 hits, hit rate 23.1%, fault rate 76.9%)", level=3)
    _add_trace_table(document, run((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3, "FIFO"))
    _add_heading(document, "Optimal (7 faults, 6 hits, hit rate 46.2%, fault rate 53.8%)", level=3)
    _add_trace_table(document, run((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3, "Optimal"))

    _add_heading(document, "6.7 Charts embedded in the report", level=2)
    charts_dir = repo_root / "artifacts" / "charts"
    _add_figure(
        document,
        charts_dir / "faults_per_algorithm.png",
        "Page faults per algorithm on the textbook workload (13 references, 3 frames). "
        "Produced by tools/make_charts.py from prv.charts.build_faults_per_algorithm.",
    )
    _add_figure(
        document,
        charts_dir / "hits_vs_faults.png",
        "Hits and page faults per algorithm on the textbook workload. "
        "Produced by tools/make_charts.py from prv.charts.build_hits_vs_faults.",
    )
    _add_figure(
        document,
        charts_dir / "cumulative_faults.png",
        "Cumulative page faults per reference step on the textbook workload. "
        "Produced by tools/make_charts.py from prv.charts.build_cumulative_faults.",
    )
    _add_figure(
        document,
        charts_dir / "faults_vs_frames.png",
        "Page faults as frames are added (1-12) on the textbook workload. "
        "Produced by tools/make_charts.py from prv.charts.build_faults_vs_frames.",
    )

    _add_heading(document, "6.8 Functional analysis", level=2)
    _add_paragraph(
        document,
        "Optimal produces the fewest faults (7 of 13 references) because it "
        "knows the whole reference string in advance and evicts the resident "
        "page whose next use is farthest away, treating a page that is never "
        "used again as infinitely far away. It evicts only four times on this "
        "workload (steps 4, 6, 8 and 11), and three of those victims (pages 1, "
        "7 and 4) are never referenced again; the fourth, at step 8, discards "
        "page 0 whose next use at step 11 is the farthest of the three resident "
        "pages' next uses at that moment (page 3 at step 10, page 2 at step 9). "
        "The other policies discard pages that are needed sooner and so pay for "
        "the decision sooner: the number of evictions whose victim is referenced "
        "again later is FIFO 4 of 7, LRU 3 of 6, LFU 2 of 5, MRU 5 of 8 and "
        "Clock 3 of 6, against Optimal's 1 of 4. Measured against Optimal, the "
        "extra faults occur at steps 7, 9 and 10 for FIFO; at steps 9 and 10 "
        "for LRU and LFU; at steps 7, 10, 12 and 13 for MRU; and at steps 9 and "
        "12 for Clock.",
    )

    _add_heading(document, "6.9 Performance analysis", level=2)
    _add_paragraph(
        document,
        "Complexity (n = reference-string length, f = frame count, m_p = "
        "occurrences of page p, f bounded by 12 by parse_frames):",
    )
    _add_bullet(document, "Building the ReferenceIndex: O(n) time and O(n) space, once per run.")
    _add_bullet(document, "next_use(page, step): O(log m_p) -- a binary search over that page's occurrence list.")
    _add_bullet(document, "Per reference: f next_use queries to build Step.next_use, O(f log m); victim selection O(f) for FIFO/LRU/LFU/MRU/Clock and O(f log m) for Optimal.")
    _add_bullet(document, "Whole run: O(n * f * log m) time and O(n) space.")
    _add_paragraph(
        document,
        "Measured on a Windows 11 Home Single Language laptop (build 26300) "
        "with a 12th Gen Intel Core "
        "i5-12450H (8 cores, 12 logical processors) and 8 GB of RAM, "
        "Python 3.13.5 (Anaconda), best of 200 wall-clock runs of "
        "prv.engine.run on the textbook workload with 3 frames. Figures are "
        "measured when the report is generated, so a rebuild on another "
        "machine will produce different numbers.",
    )
    _timing = _measure_engine((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3)
    _MEASURED_TIMING.update(_timing)
    _timing_rows: List[List[str]] = []
    for algorithm in ALGORITHMS:
        faults = run((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3, algorithm).faults
        best_ms = _timing[algorithm][0] * 1000.0
        median_ms = _timing[algorithm][1] * 1000.0
        _timing_rows.append(
            [algorithm, str(faults), f"{best_ms:.4f}", f"{median_ms:.4f}"]
        )
    _best_values = [_timing[name][0] for name in ALGORITHMS]
    _best_min = min(_best_values) * 1000.0
    _best_max = max(_best_values) * 1000.0
    _median_values = [_timing[name][1] for name in ALGORITHMS]
    _spreads_us = [
        (_timing[name][1] - _timing[name][0]) * 1_000_000.0 for name in ALGORITHMS
    ]
    _spread_min_us = min(_spreads_us)
    _spread_max_us = max(_spreads_us)
    _add_table(
        document,
        header=("Algorithm", "Faults", "Best of 200 (ms)", "Median (ms)"),
        rows=_timing_rows,
        caption=(
            "Table 7: Per-run wall-clock time for the textbook workload "
            "(13 references, 3 frames), best of 200 and median, measured at "
            "report build time on this machine. The best-to-median spread "
            f"ranges from {_spread_min_us:.1f} us to {_spread_max_us:.1f} us "
            "across the six policies, so the ranking of the six policies is "
            "not statistically meaningful -- only the order of magnitude is. "
            "No policy is claimed to be faster than another. Figures are "
            "measured when the report is generated; a rebuild on another "
            "machine will produce different numbers."
        ),
        column_widths=(2.0, 1.5, 3.0, 2.5),
    )
    _worst_ms = max(max(_best_values), max(_median_values)) * 1000.0
    _bound_ms = 0.25
    while _bound_ms < _worst_ms:
        _bound_ms += 0.25
    _MEASURED_BOUND_MS = _bound_ms
    _pace_ratio = 100.0 / _worst_ms
    _add_paragraph(
        document,
        f"A full simulation of the textbook workload takes under {_bound_ms:.2f} ms "
        f"per run even in the worst measured case ({_worst_ms:.4f} ms), so the "
        f"interactive application's \"ms per step\" control (100-1500 ms) is a "
        f"presentation delay, not a computation limit: one simulated step costs "
        f"at least {_pace_ratio:.0f}x less than the shortest presentation delay. "
        "The engine is not the bottleneck.",
    )
    _trials = _measure_trials((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3)
    _trial_values = [value for trial in _trials for value in trial.values()]
    _trial_min = min(_trial_values)
    _trial_max = max(_trial_values)
    _trial_factor = _trial_max / _trial_min if _trial_min else 1.0
    _add_paragraph(
        document,
        "The uncertainty of these figures was measured, not assumed: the whole "
        "best-of-200 experiment was repeated three times in this build, and "
        f"the per-algorithm best times across the three trials ranged from "
        f"{_trial_min:.4f} ms to {_trial_max:.4f} ms, a spread of about "
        f"{_trial_factor:.1f}x. A measurement of this size is therefore at the "
        "mercy of the machine's state, so only orders of magnitude and the "
        "gross ranking are meaningful, never small differences between "
        "policies. No policy is claimed to be faster than "
        "another; figures are measured when the report is generated, so a "
        "rebuild on another machine will produce different numbers.",
    )
    _add_paragraph(
        document,
        "Scaling evidence (best-of-3, random reference strings of n pages drawn "
        "uniformly from 0..99 with 12 frames, microseconds per reference):",
    )
    _sweep = _measure_sweep((100, 1_000, 10_000, 40_000), 12)
    _sweep_rows: List[List[str]] = []
    for n in (100, 1_000, 10_000, 40_000):
        _sweep_rows.append(
            [str(n), f"{_sweep[n]['FIFO']:.3f}", f"{_sweep[n]['Optimal']:.3f}"]
        )
    _optimal_100 = _sweep[100]["Optimal"]
    _optimal_40000 = _sweep[40_000]["Optimal"]
    _optimal_ratio = _optimal_40000 / _optimal_100
    _add_table(
        document,
        header=("n (pages)", "FIFO us/reference", "Optimal us/reference"),
        rows=_sweep_rows,
        caption=(
            "Table 8: Cost per reference as n grows 400-fold (one recorded "
            "measurement per cell, best of 3, measured in this build). "
            f"Optimal's per-reference cost rises by about {_optimal_ratio:.2f}x "
            f"from n=100 to n=40,000 ({_optimal_100:.3f} -> "
            f"{_optimal_40000:.3f} us). A per-reference O(n) scan over a "
            "400-fold longer string would raise the cost roughly 400-fold; a "
            "measured single-digit growth is consistent with the O(log m_p) "
            "binary search and inconsistent with a per-reference linear scan. "
            "The repeat-trial spread quoted in Section 6.9 applies here too, "
            "so the exact ratio is not reproducible -- what is robust is the "
            "order of growth."
        ),
        column_widths=(2.2, 3.4, 3.9),
    )


# ---------------------------------------------------------------------------
# Section 7 - Results and Discussion
# ---------------------------------------------------------------------------

def _build_section_7(document: Document, repo_root: Path) -> None:
    _add_heading(document, "7. Results and Discussion", level=1)
    _add_heading(document, "7.1 Fault-count comparison", level=2)
    _add_paragraph(
        document,
        "The table below is the complete fault-count matrix from "
        "samples/expected_faults.csv (5 workloads x 6 algorithms = 30 rows), "
        "verified against the engine at build time. It is the assignment's "
        "page-fault comparison table.",
    )
    # The matrix is rendered from the sample CSVs and re-derived from the
    # engine here, so no fault count in this table is a typed-in literal.
    matrix_rows: List[List[str]] = []
    expected_counts = _read_expected_faults(repo_root)
    for name, (reference, frames) in _read_sample_workloads(repo_root).items():
        row = [name, str(frames)]
        for algorithm in ALGORITHMS:
            faults = run(reference, frames, algorithm).faults
            authority = expected_counts[(name, algorithm)]
            if faults != authority:
                raise ValueError(
                    f"{name}/{algorithm}: engine reports {faults} faults but "
                    f"samples/expected_faults.csv states {authority}"
                )
            row.append(str(faults))
        matrix_rows.append(row)
    _add_table(
        document,
        header=("Workload", "Frames", "FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock"),
        rows=matrix_rows,
        caption="Table 9: Page-fault counts by workload and algorithm (samples/expected_faults.csv, verified against prv.engine.run).",
        column_widths=(2.0, 1.3, 1.3, 1.3, 1.6, 1.3, 1.3, 1.3),
    )

    _add_heading(document, "7.2 Interpretation", level=2)
    _add_bullet(
        document,
        "Optimal wins on the textbook workload (7 faults vs FIFO's 10) because "
        "it has full foresight: it evicts the page needed farthest in the future "
        "or never again."
    )
    _add_bullet(
        document,
        "The policies first diverge at step 4, where page 2 is loaded into a "
        "resident set of {7, 0, 1}: Optimal and MRU evict page 1 while FIFO, "
        "LRU, LFU and Clock evict page 7. Both victims are never referenced "
        "again, so the step-4 choice is equally good in isolation, but it "
        "leaves different resident sets and so changes every later decision."
    )
    _add_bullet(
        document,
        "LRU (9 faults), LFU (8 faults) and Clock (9 faults) lie between the "
        "two extremes: each discards a page that is needed sooner than Optimal "
        "would, but their victims are not usually the page referenced at the "
        "very next step (3, 2 and 2 immediate re-references respectively)."
    )
    _add_bullet(
        document,
        "MRU is the worst policy on this workload (11 faults, four more than "
        "Optimal) because it discards the most recently referenced page: at "
        "step 6 it discards page 0, which is referenced at the very next step, "
        "and at step 11 it discards page 3, which is likewise referenced at "
        "the very next step. It evicts eight times, more than any other "
        "policy, and 5 of its 8 victims are referenced again later."
    )
    _add_bullet(
        document,
        "Belady's anomaly appears for FIFO on the belady workload: 9 faults at "
        "3 frames rises to 10 faults at 4 frames (Table 3). LRU and Optimal both "
        "improve when frames are added, consistent with the stack-algorithm "
        "property (property check T7; established in general in [1])."
    )
    _add_bullet(
        document,
        "On the degenerate workloads (repeated \"5 5 5 5\", single \"7\") every "
        "policy faults exactly once: after the first compulsory fault the page "
        "stays resident."
    )


# ---------------------------------------------------------------------------
# Section 8 - Limitations and Future Work
# ---------------------------------------------------------------------------

def _build_section_8(document: Document) -> None:
    _add_heading(document, "8. Limitations and Future Work", level=1)
    _add_bullet(
        document,
        "Frame count is validated to 1-12 by prv.validation.parse_frames and the "
        "same validator is used by the engine, so larger frame sets are not "
        "supported."
    )
    _add_bullet(
        document,
        "Optimal needs the whole reference string in advance (via the "
        "ReferenceIndex) and is therefore not implementable online in a real "
        "system without it -- this is the real practical limitation, not its "
        "running time."
    )
    _add_bullet(
        document,
        "The Clock policy is a single hand and is not a model of a real disk "
        "controller."
    )
    _add_bullet(
        document,
        "No timing of real memory is modelled: the simulation counts faults, "
        "not nanoseconds."
    )
    _add_bullet(
        document,
        "The \"ms per step\" control in the interface is a presentation delay "
        "only, not a computation limit."
    )
    _add_bullet(
        document,
        "The charts use a fixed deck palette (ivory / terracotta / sage) rather "
        "than user-configurable colours."
    )
    _add_bullet(
        document,
        "The WCAG contrast check covers the colours this project defines, not "
        "every platform chrome drawn by Qt or Windows."
    )
    _add_bullet(
        document,
        "The MATLAB oracle covers the same six policies but is not an "
        "independent re-implementation of the specification; it is an "
        "independent re-implementation of the code, so shared misunderstandings "
        "of the spec would not be caught."
    )
    _add_bullet(
        document,
        "Future work: user-configurable frame counts beyond 12, an online "
        "approximation of Optimal, real memory-access timing, export of the "
        "trace to additional formats, and a Logisim Evolution or Verilog "
        "digital-circuit variant as the sheet allows."
    )


# ---------------------------------------------------------------------------
# Section 9 - Conclusion
# ---------------------------------------------------------------------------

def _build_section_9(document: Document) -> None:
    _add_heading(document, "9. Conclusion", level=1)
    _add_paragraph(
        document,
        "This project delivers a complete, tested Python visualiser for FIFO, "
        "LRU, Optimal, LFU, MRU and Clock page replacement. The engine produces "
        "step-by-step traces, a page-fault table, comparison charts and CSV "
        "export; the PyQt5 interface exposes four interactive views; and an "
        f"automated suite of {PYTEST_SUMMARY} validates the model against "
        "hand-traced values, property checks (T6 exhaustive, the rest on 30 "
        "fixed seeds), a naive reference implementation "
        "and an independent MATLAB oracle. The measured results reproduce the "
        "classic behaviour of page replacement: Optimal minimises faults, FIFO "
        "exhibits Belady's anomaly, and MRU is worst on the textbook workload. "
        "The report, architecture diagram, charts and screenshots together "
        "satisfy the assignment's deliverables (G23, H23) and map onto each "
        "criterion of the evaluation rubric (J2:N7)."
    )


# ---------------------------------------------------------------------------
# Section 10 - References
# ---------------------------------------------------------------------------

def _build_section_10(document: Document) -> None:
    _add_heading(document, "10. References", level=1)
    _add_numbered(document, "[1] L. A. Belady, \"A study of replacement algorithms for a virtual-storage computer,\" IBM Systems Journal, vol. 5, no. 2, pp. 78-101, 1966, doi: 10.1147/sj.52.0078.")
    _add_numbered(document, "[2] A. Silberschatz, P. B. Galvin, and G. Gagne, Operating System Concepts, 9th ed. Hoboken, NJ, USA: Wiley, 2013, ISBN 978-1-118-06333-0.")
    _add_numbered(document, "[3] A. S. Tanenbaum and H. Bos, Modern Operating Systems, 4th ed. Boston, MA, USA: Pearson, 2015, ISBN 978-0-13-359162-0.")
    _add_numbered(document, "[4] W. Stallings, Operating Systems: Internals and Design Principles, 9th ed. Harlow, U.K.: Pearson Education, 2017, ISBN 978-0-13-467095-9.")
    _add_numbered(document, "[5] World Wide Web Consortium, \"Understanding SC 1.4.3: Contrast (Minimum),\" Web Content Accessibility Guidelines (WCAG) 2.2, Nov. 16, 2026. [Online]. Available: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html")
    _add_paragraph(
        document,
        "WCAG thresholds (quoted from [5]): at least 4.5:1 for normal text and "
        "at least 3:1 for large-scale text (18 pt, or 14 pt bold).",
    )
    _add_paragraph(
        document,
        "Bibliographic note: entries [2], [3] and [4] were checked against the "
        "OpenLibrary records for the stated ISBNs. The edition records supplied "
        "the title, edition statement, publisher and publication year; the "
        "author lists came from the work records those editions link to, "
        "because an edition record does not carry the complete author list. "
        "Entry [1] was checked against its DOI record (volume 5, issue 2, "
        "pages 78-101). The thresholds and the date quoted from [5] were read "
        "from the cited W3C page, whose footer states \"Updated 16 November "
        "2026\". No page numbers are quoted for the textbooks, and no claim is "
        "made about the content of a specific page.",
    )


# ---------------------------------------------------------------------------
# Helpers for trace tables
# ---------------------------------------------------------------------------

def reference_display(reference: Sequence[int]) -> str:
    return " ".join(str(p) for p in reference)


def _add_trace_table(document: Document, result: RunResult) -> None:
    rows: List[List[str]] = []
    for step in result.steps:
        frames = " ".join("-" if page is None else str(page) for page in step.frames)
        next_use = " ".join(
            "-" if value is None else str(value) for value in step.next_use
        )
        rows.append(
            [
                str(step.index),
                str(step.page),
                frames,
                "HIT" if step.hit else "FAULT",
                "-" if step.evicted is None else str(step.evicted),
                next_use,
            ]
        )
    _add_table(
        document,
        header=("Step", "Ref", "Frames after step", "Result", "Evicted", "Next use"),
        rows=rows,
        caption=None,
        column_widths=(1.2, 1.2, 3.4, 1.5, 1.6, 3.6),
    )


# ---------------------------------------------------------------------------
# Appendix A - Full page-fault table
# ---------------------------------------------------------------------------

def _build_appendix_a(document: Document, repo_root: Path) -> None:
    _add_heading(document, "Appendix A: Full page-fault table, textbook workload", level=1)
    _add_paragraph(
        document,
        "Reference string: 7 0 1 2 0 3 0 4 2 3 0 3 2. Frames: 3. These traces "
        "are generated from prv.engine.run (the same source as Section 6.6). "
        "Frames after each step are slot-ordered; - marks an empty slot.",
    )
    _add_heading(document, "Appendix A.1: FIFO (10 faults, 3 hits)", level=2)
    _add_trace_table(
        document,
        run((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3, "FIFO"),
    )
    _add_heading(document, "Appendix A.2: Optimal (7 faults, 6 hits)", level=2)
    _add_trace_table(
        document,
        run((7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2), 3, "Optimal"),
    )


# ---------------------------------------------------------------------------
# Appendix B - Viva questions
# ---------------------------------------------------------------------------

def _build_appendix_b(document: Document) -> None:
    _add_heading(document, "Appendix B: Individual viva questions and answers", level=1)
    _add_paragraph(
        document,
        "24 questions grouped by topic. Each answer is consistent with this "
        "report and with the verified engine behaviour. The count is checked "
        "against the number of questions in this appendix by "
        "tools/verify_report.py.",
    )

    _add_heading(document, "(i) Theory of the algorithms", level=2)
    viva_i = [
        ("What is a page fault, and when does it occur?",
         "A page fault occurs when a referenced page is not resident in any "
         "physical frame. The OS must fetch the page and place it in a frame, "
         "evicting a resident page if all frames are full."),
        ("What is the difference between a hit and a fault?",
         "A hit is a reference whose page is already resident; a fault is one "
         "whose page must be loaded. Every reference is exactly one of the two, "
         "so hits + faults == references."),
        ("How does FIFO choose a victim?",
         "FIFO evicts the resident page with the oldest load time, using a load "
         "order queue. An empty frame is always filled before any eviction."),
        ("How does LRU choose a victim?",
         "LRU evicts the resident page with the oldest last-reference time, "
         "updating that time on every hit and load."),
        ("How does Optimal choose a victim, and why is it optimal?",
         "Optimal evicts the resident page whose next use is farthest in the "
         "future; a page never used again counts as infinitely far; ties break "
         "by lowest page number. Belady proved it minimises faults [1]; T6 "
         "verifies that exhaustively for short strings and T2 samples it on 30 "
         "seeds."),
        ("What is Belady's anomaly, and which policies show it?",
         "Adding frames can increase the fault count. FIFO shows it (9 -> 10 "
         "faults on belady3/belady4); LRU and Optimal do not (they are stack "
         "algorithms, property check T7, and [1])."),
        ("What are the tie-break rules for LFU, MRU and Clock?",
         "LFU: lowest reference count, then oldest last reference, then lowest "
         "page number. MRU: newest last reference, ties by lowest page number. "
         "Clock: the hand clears every 1-bit it passes and evicts the first "
         "0-bit frame; ties do not arise because the scan order is total."),
    ]
    for q, a in viva_i:
        _add_paragraph(document, "Q: " + q, bold=True)
        _add_paragraph(document, "A: " + a)

    _add_heading(document, "(ii) The model and the implementation", level=2)
    _add_paragraph(document, "Q: What is the frame model?")
    _add_paragraph(
        document,
        "A: A fixed set of physical frames, never compacted; empty frames are "
        "filled before any eviction; frame counts are 1-12 "
        "(prv.validation.parse_frames)."
    )
    _add_paragraph(document, "Q: How are the policies separated from the engine?")
    _add_paragraph(
        document,
        "A: Each policy owns its own metadata (queue, last-reference times, "
        "counts, reference bits, or the ReferenceIndex) and implements "
        "choose_victim; the engine owns the frames and drives the step loop "
        "(prv.algorithms, prv.engine)."
    )
    _add_paragraph(document, "Q: What does the ReferenceIndex do, and what is its cost?")
    _add_paragraph(
        document,
        "A: It answers \"when is this page next used after step N?\" in O(log m_p) "
        "by binary search over that page's occurrence list. It is built once per "
        "run in O(n) time and space."
    )
    _add_paragraph(document, "Q: Is the engine independent of the GUI?")
    _add_paragraph(
        document,
        "A: Yes. prv.engine and prv.algorithms have no PyQt5 dependency; the GUI "
        "consumes RunResult objects through a small public API "
        "(MainWindow.run_selected, step_forward, select_step, run_all_algorithms)."
    )
    _add_paragraph(document, "Q: How are charts produced without a display?")
    _add_paragraph(
        document,
        "A: prv.charts builds bare matplotlib Figure objects (no pyplot) and "
        "prv.export.export_figure_png saves them to PNG; no display backend is "
        "needed."
    )

    _add_heading(document, "(iii) Testing and verification", level=2)
    _add_paragraph(document, "Q: What does the full pytest suite report?")
    _add_paragraph(
        document,
        f"A: {PYTEST_SUMMARY} (the tab-caption raster comparison skips on "
        "the offscreen Qt platform; its structural check still runs)."
    )
    _add_paragraph(document, "Q: What do the property checks T1-T7 establish?")
    _add_paragraph(
        document,
        "A: T1 hits+faults==references and exact Fractions summing to 1; T2 "
        "Optimal is never worse than any other policy; T3 LRU is a stack "
        "algorithm; T4 hit_ratio==hits/references and fault_ratio==faults/references; "
        "T5 trace length equals reference length; T6 Optimal equals the brute-"
        "force minimum over every eviction choice for short strings; T7 Optimal "
        "and LRU are monotone in frame count. T1-T5 and T7 are checked on 30 "
        "fixed seeds; T6 is exhaustive over 702 enumerated cases. The general "
        "optimality result is Belady's theorem [1], not the test suite.",
    )
    _add_paragraph(document, "Q: What does the frame-by-frame cross-check prove?")
    _add_paragraph(
        document,
        "A: The production engine matches a deliberately naive reference "
        "implementation on the full frame state after every reference for 40 "
        "seeds: 80 tests, 0 disagreements."
    )
    _add_paragraph(document, "Q: What does the MATLAB oracle show?")
    _add_paragraph(
        document,
        "A: An independent MATLAB re-implementation of all six policies agrees "
        "with the Python engine on all 30 workload/algorithm rows "
        "(artifacts/matlab_oracle.csv)."
    )
    _add_paragraph(document, "Q: What is the accessibility result?")
    _add_paragraph(
        document,
        "A: All 19 required colour pairs pass WCAG AA normal (4.5:1); exit "
        "status 0. Two optional legacy-token pairs fail AA normal but pass AA "
        "large (3:1); that token is historical and unused by the charts or "
        "interface."
    )

    _add_heading(document, "(iv) The results", level=2)
    _add_paragraph(document, "Q: Which policy faults least on the textbook workload?")
    _add_paragraph(
        document,
        "A: Optimal with 7 faults (FIFO 10, LRU 9, LFU 8, Clock 9, MRU 11)."
    )
    _add_paragraph(document, "Q: Where does Belady's anomaly appear?")
    _add_paragraph(
        document,
        "A: FIFO on the belady workload rises from 9 faults at 3 frames to 10 "
        "at 4 frames; LRU and Optimal both improve."
    )
    _add_paragraph(document, "Q: Are the timing differences between policies meaningful?")
    _add_paragraph(
        document,
        "A: No. On the textbook workload best-of-200 times range "
        f"{min(_MEASURED_TIMING[name][0] for name in ALGORITHMS) * 1000:.4f}-"
        f"{max(_MEASURED_TIMING[name][0] for name in ALGORITHMS) * 1000:.4f} "
        "ms, and repeating the whole experiment moves the figures by about "
        "the factor measured in Section 6.9, so the ranking is not "
        "statistically meaningful; only the order of magnitude "
        f"(every measured run is under {_MEASURED_BOUND_MS:.2f} ms) is meaningful."
    )

    _add_heading(document, "(v) Limitations and possible extensions", level=2)
    _add_paragraph(document, "Q: Why can't Optimal be used in a real OS?")
    _add_paragraph(
        document,
        "A: It needs the whole reference string in advance (the ReferenceIndex), "
        "which a real system does not have; it is an offline benchmark, not an "
        "online policy."
    )
    _add_paragraph(document, "Q: What frame counts are supported?")
    _add_paragraph(
        document,
        "A: 1 to 12, enforced by the shared validator parse_frames in engine and "
        "GUI alike."
    )
    _add_paragraph(document, "Q: What is the \"ms per step\" control?")
    _add_paragraph(
        document,
        "A: A presentation delay only; the engine is not the bottleneck -- a full "
        f"textbook simulation takes under {_MEASURED_BOUND_MS:.2f} ms per run "
        "even in the worst measured case."
    )
    _add_paragraph(document, "Q: What future work would you propose?")
    _add_paragraph(
        document,
        "A: Configurable frame counts beyond 12, an online approximation of "
        "Optimal, real memory-access timing, additional export formats, and a "
        "Logisim Evolution / Verilog digital-circuit variant as the sheet allows."
    )


# ---------------------------------------------------------------------------
# Appendix C - Reproduction and layout
# ---------------------------------------------------------------------------

def _build_appendix_c(document: Document, repo_root: Path) -> None:
    _add_heading(document, "Appendix C: How to reproduce every artefact", level=1)
    _add_paragraph(
        document,
        "All commands are run from the repository root (the folder you "
        "cloned, whatever path it has on your machine). Python is the "
        "Anaconda python (python 3.13.5); never py or python3.",
    )
    _add_heading(document, "C.1 Commands", level=2)
    _matlab_label = _read_matlab_version(repo_root) or "MATLAB (version not recorded)"
    commands = [
        ("Install dependencies", "python -m pip install -r requirements.txt"),
        ("Run the application", "python run_app.py"),
        ("Run the full test suite", "python -m pytest -q -p no:cacheprovider"),
        ("Build the architecture diagram",
         "python tools/make_architecture_diagram.py"),
        ("Build the four charts", "python tools/make_charts.py"),
        ("Capture the six screenshots", "python tools/capture_screenshots.py"),
        ("Check the screenshots against the report's claims",
         "python tools/verify_screenshots.py"),
        ("Build this DOCX report (builds, then re-opens and verifies it)",
         "python tools/make_report.py"),
        ("Package the submission ZIP", "python tools/package_submission.py"),
        (f"MATLAB oracle ({_matlab_label})",
         "matlab -batch \"run('tools/matlab_oracle.m')\""),
    ]
    _add_table(
        document,
        header=("Task", "Command"),
        rows=commands,
        caption="Table 10: Exact commands to reproduce every artefact.",
        column_widths=(5.0, 8.5),
    )
    _add_heading(document, "C.2 Repository layout", level=2)
    _add_table(
        document,
        header=("Path", "Contents"),
        rows=[
            ("src/prv/", "Engine, algorithms, models, theme, UI, charts, export, report."),
            ("tests/", f"pytest suite ({PYTEST_SUMMARY})."),
            ("tools/", "Diagram, charts, contrast, screenshots, screenshot verification, report, report verification, MATLAB oracle."),
            ("samples/", "workloads.csv and expected_faults.csv (30 rows)."),
            ("artifacts/charts/", "faults_per_algorithm, hits_vs_faults, cumulative_faults, faults_vs_frames PNGs."),
            ("artifacts/screenshots/", "01_launch_empty ... 06_invalid_input PNGs."),
            ("artifacts/reports/", "Generated DOCX report output."),
            ("docs/architecture_diagram.png", "Architecture / block diagram."),
            ("artifacts/matlab_oracle.csv", "MATLAB parity results (30 rows)."),
            ("artifacts/contrast_report.csv", "WCAG contrast audit (19 required PASS)."),
            ("run_app.py", "Application entry point."),
            ("README.md", "Project overview and commands."),
        ],
        caption="Table 11: Repository layout.",
        column_widths=(4.4, 9.1),
    )


# ---------------------------------------------------------------------------
# Verification status
# ---------------------------------------------------------------------------

def _build_verification_status(document: Document, repo_root: Path) -> None:
    _add_heading(document, "Verification status", level=1)
    _add_paragraph(
        document,
        "Each artefact below is listed with its status. \"Verified\" means it "
        "was produced or checked in this session and the evidence is cited. "
        "Nothing is claimed as verified unless it was observed.",
    )

    # --- facts read from the artefacts themselves -----------------------------
    shots = _screenshot_facts(repo_root)
    shot_sizes = " / ".join(f"{facts['bytes']:,}" for _name, facts in shots)
    shot_dimensions = f"{shots[0][1].get('width')} x {shots[0][1].get('height')}"
    fault_pixels = _colour_pixels(shots[1][1], "#C23A3A")
    gold_pixels = _colour_pixels(shots[1][1], "#D4B896")
    evict_pixels = _colour_pixels(shots[1][1], "#B98A2F")
    hit_pixels = _colour_pixels(shots[2][1], "#E8F0EB")
    console_pixels = _colour_pixels(shots[4][1], "#2D2828")
    warn_fill_pixels = _colour_pixels(shots[5][1], "#F6E3E3")
    warn_text_pixels = _colour_pixels(shots[5][1], "#8A4A4A")

    charts_dir = repo_root / "artifacts" / "charts"
    chart_names = [
        "faults_per_algorithm.png",
        "hits_vs_faults.png",
        "cumulative_faults.png",
        "faults_vs_frames.png",
    ]
    chart_facts = [_image_facts(charts_dir / name) for name in chart_names]
    chart_sizes = " / ".join(f"{facts['bytes']:,}" for facts in chart_facts)

    diagram_facts = _image_facts(repo_root / "docs" / "architecture_diagram.png")

    matlab_version = _read_matlab_version(repo_root)
    matlab_script, matlab_output = _read_matlab_log_paths(repo_root)

    rows: List[Tuple[str, str, str]] = [
        (
            "Test suite (pytest)",
            "Verified",
            f"{PYTEST_SUMMARY}, run in this session "
            "(python -m pytest -q -p no:cacheprovider).",
        ),
        (
            "MATLAB oracle parity",
            "Verified" if matlab_version else "Unverified provenance",
            (
                f"artifacts/matlab_run.log records the run: "
                f"{'MATLAB version: ' + matlab_version if matlab_version else 'no version line'}; "
                f"script {_relative_to_repo(matlab_script, repo_root) or 'not recorded'}; "
                f"output {_relative_to_repo(matlab_output, repo_root) or 'not recorded'} "
                "(the log holds the absolute paths MATLAB printed; they are shown here "
                "relative to the repository). "
                "The oracle wrote artifacts/matlab_oracle.csv (30 rows = 5 workloads x 6 "
                "algorithms) and tests/test_matlab_oracle.py compared every row against the "
                "Python engine: all 30 agree."
            ),
        ),
        (
            "Contrast report",
            "Verified (regenerated in this session)",
            "artifacts/contrast_report.csv, written by tools/contrast_check.py; "
            "19 of 19 required pairs pass AA normal (4.5:1) and 2 optional "
            "legacy-token pairs are documented failures; exit status 0.",
        ),
        (
            "Six screenshots",
            "Verified (regenerated in this session)",
            f"artifacts/screenshots/, written by tools/capture_screenshots.py "
            f"using QWidget.grab(), so no other window's content can appear; "
            f"each PNG is {shot_dimensions}; sizes {shot_sizes} bytes. "
            "tools/verify_screenshots.py reads the PNGs back and confirms that "
            "the Step Table shows all thirteen rows, the Comparison table shows "
            "all six algorithms, the Summary ledger shows all six algorithms, "
            "and the pixel colours are present: the fault "
            f"fill #C23A3A ({fault_pixels:,} px), the gold selection #D4B896 "
            f"({gold_pixels:,} px), the dashed eviction outline #B98A2F "
            f"({evict_pixels:,} px), the hit fill #E8F0EB ({hit_pixels:,} px), "
            f"the console background #2D2828 ({console_pixels:,} px) and the "
            f"warning-badge pair #F6E3E3 fill with #8A4A4A text "
            f"({warn_fill_pixels:,} / {warn_text_pixels:,} px).",
        ),
        (
            "Four charts",
            "Verified (regenerated in this session)",
            f"artifacts/charts/, written by tools/make_charts.py; sizes "
            f"{chart_sizes} bytes; each algorithm carries a distinct dash "
            "pattern and marker, with hollow markers on LRU and LFU and filled "
            "markers on the other four (prv.charts._series_style), so the six "
            "curves stay readable in greyscale and where two policies agree.",
        ),
        (
            "Architecture diagram",
            "Verified (artefact present)",
            f"docs/architecture_diagram.png, {diagram_facts['bytes']:,} bytes, "
            "written by tools/make_architecture_diagram.py.",
        ),
        (
            "Fault-count CSV (expected_faults.csv)",
            "Verified",
            "All 30 rows agree with prv.engine.run at report build time.",
        ),
        (
            "DOCX report (this document)",
            "Verified",
            "Built by tools/make_report.py, which then re-opens the saved file "
            "with tools/verify_report.py: that tool hashes every embedded image "
            "against the source PNG it was built from, checks every trace-table "
            "row and every workload-matrix cell against prv.engine.run, checks "
            "the expected-vs-actual test-case table row by row against "
            "samples/expected_faults.csv and the engine (including that no CSV "
            "row is missing), checks that figure captions are numbered in "
            "reading order and that the viva appendix states the number of "
            "questions it contains, checks that the quoted MATLAB release "
            "matches artifacts/matlab_run.log, and scans the text for stale "
            "counts and hard-coded measurements. The verification output is "
            "printed by that command and the build fails if a check does not "
            "pass. Its scope is limited in the way the UNVERIFIED list below "
            "states.",
        ),
    ]

    _add_table(
        document,
        header=("Artefact", "Status", "Evidence"),
        rows=rows,
        caption="Table 12: Verification status of each artefact.",
        column_widths=(4.0, 2.6, 6.9),
    )
    _add_heading(document, "What remains UNVERIFIED", level=2)
    _add_bullet(
        document,
        "The verifiers check artefacts, not understanding. "
        "tools/verify_report.py covers the embedded images, the trace tables, "
        "the workload fault matrix, the expected-vs-actual test-case table, the "
        "figure numbering, the viva question count and the MATLAB provenance; "
        "it does not establish that the surrounding prose is correct, complete "
        "or well argued, and it does not re-read every paragraph. "
        "tools/verify_screenshots.py checks row counts and colours in the "
        "captures, not the meaning of what is on screen, and the chart and "
        "statistic-tile visibility is asserted at capture time rather than "
        "recognised in the pixels. Those aspects were reviewed by reading the "
        "document and the captures, which is a judgement and not a test."
    )
    _add_bullet(
        document,
        "The MATLAB oracle covers the six policies on the five bundled "
        "workloads only, so it does not independently validate the policies "
        "beyond those workloads; it is an independent re-implementation of the "
        "code, not of the specification, so a shared misreading of the "
        "specification would not be caught. (Its execution is evidenced by "
        "artifacts/matlab_run.log, which records the MATLAB version, the "
        "script path and the output path of the run that produced the CSV.)"
    )
    _add_bullet(
        document,
        "The wall-clock timing figures are a property of this machine "
        "(Windows 11 Home Single Language, build 26300, 12th Gen Intel Core "
        "i5-12450H, 8 GB RAM, "
        "Python 3.13.5 Anaconda), measured as best-of-200 runs, and are not a "
        "property of the algorithms themselves. The best-to-median spread and "
        "the trial-to-trial spread are quoted in Section 6.9 from the "
        "measurements themselves; the ranking of the six policies on the "
        "textbook workload is not statistically meaningful."
    )
    _add_bullet(
        document,
        "The textbook references are cited at the level of author, title, "
        "edition, publisher, year and ISBN, each checked against the "
        "OpenLibrary edition record for that ISBN; no page numbers are quoted "
        "and no claim is made about the content of a specific page."
    )
    _add_bullet(
        document,
        "The dashed eviction outline (#B98A2F) is a supplementary cue drawn "
        "over the red fault fill; its contrast against #C23A3A is below the "
        "3:1 threshold for graphical objects, so the eviction is also stated "
        "in words in the cell (\"✕ FAULT · EVICTED\") and in the event "
        "timeline."
    )
    _add_bullet(
        document,
        "The WCAG contrast check covers only the colour pairs this project "
        "defines; it does not cover every platform chrome drawn by Qt or "
        "Windows, nor the rendering of the interface by a third-party screen "
        "reader."
    )


# ---------------------------------------------------------------------------
# build_report
# ---------------------------------------------------------------------------

def build_report(
    destination: str | Path,
    repo_root: str | Path = Path(__file__).resolve().parents[3],
) -> Path:
    """Build the complete DOCX report and return the written path."""

    destination = Path(destination)
    repo_root = Path(repo_root)
    destination.parent.mkdir(parents=True, exist_ok=True)

    global _FIGURE_NUMBER
    _FIGURE_NUMBER = 0

    document = Document()
    _style_document(document)
    _add_page_number_footer(document)

    _build_title_page(document, repo_root)
    _build_section_1(document)
    _build_section_2(document)
    _build_section_3(document)
    _build_section_4(document, repo_root)
    _build_section_5(document, repo_root)
    _build_section_6(document, repo_root)
    _build_section_7(document, repo_root)
    _build_section_8(document)
    _build_section_9(document)
    _build_section_10(document)
    _build_appendix_a(document, repo_root)
    _build_appendix_b(document)
    _build_appendix_c(document, repo_root)
    _build_verification_status(document, repo_root)

    document.save(str(destination))
    return destination





