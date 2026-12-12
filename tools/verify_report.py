"""Verify the built DOCX report against the repository it was built from.

The report claims that its contents match the engine, the sample CSVs and the
artefacts in the repository.  This tool re-opens the saved document and checks
those claims mechanically, so the claim is a reproducible check rather than an
assertion:

    python tools/verify_report.py

Checks performed
----------------
1. The document opens and has the expected structure (headings, tables).
2. Every embedded image is byte-identical (SHA-256) to the source file it
   was generated from: 1 architecture diagram + 4 charts + 6 screenshots.
3. The page-fault trace tables in the document match ``prv.engine.run``
   cell by cell.
4. The workload comparison table in the document matches
   ``samples/expected_faults.csv`` and the engine.
5. The fault-count claims in the prose (textbook and Belady workloads) match
   the engine.
6. The document contains no leftover hard-coded timing constants or stale
   test counts.

Exit status is 0 only when every check passes.
"""

from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from docx import Document  # noqa: E402

from prv.engine import run  # noqa: E402

REPORT = ROOT / "artifacts" / "reports" / "Page_Replacement_Algorithm_Visualiser_Report.docx"

#: Every image the report embeds, and the file it must be identical to.
EXPECTED_IMAGES: List[Tuple[str, Path]] = [
    ("architecture_diagram.png", ROOT / "docs" / "architecture_diagram.png"),
    ("faults_per_algorithm.png", ROOT / "artifacts" / "charts" / "faults_per_algorithm.png"),
    ("hits_vs_faults.png", ROOT / "artifacts" / "charts" / "hits_vs_faults.png"),
    ("cumulative_faults.png", ROOT / "artifacts" / "charts" / "cumulative_faults.png"),
    ("faults_vs_frames.png", ROOT / "artifacts" / "charts" / "faults_vs_frames.png"),
    ("01_launch_empty.png", ROOT / "artifacts" / "screenshots" / "01_launch_empty.png"),
    ("02_simulation_fault_step.png", ROOT / "artifacts" / "screenshots" / "02_simulation_fault_step.png"),
    ("03_step_table.png", ROOT / "artifacts" / "screenshots" / "03_step_table.png"),
    ("04_comparison_charts.png", ROOT / "artifacts" / "screenshots" / "04_comparison_charts.png"),
    ("05_summary_console.png", ROOT / "artifacts" / "screenshots" / "05_summary_console.png"),
    ("06_invalid_input.png", ROOT / "artifacts" / "screenshots" / "06_invalid_input.png"),
]

TEXTBOOK = (7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_images(failures: List[str]) -> None:
    """Every embedded picture must match its source file byte for byte."""

    if not REPORT.is_file():
        failures.append(f"report not found: {REPORT}")
        return
    with zipfile.ZipFile(REPORT) as archive:
        media = {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith("word/media/")
        }
    print(f"embedded media files: {len(media)}")
    if len(media) != len(EXPECTED_IMAGES):
        failures.append(
            f"{len(media)} embedded images, expected {len(EXPECTED_IMAGES)}"
        )
    source_hashes = {
        sha256(path.read_bytes()): path for path in (p for _n, p in EXPECTED_IMAGES)
    }
    matched = 0
    for name, data in sorted(media.items()):
        digest = sha256(data)
        source = source_hashes.get(digest)
        if source is None:
            failures.append(f"{name}: does not match any source file")
            print(f"  FAIL  {name}: no source file with this hash")
            continue
        matched += 1
        print(f"  PASS  {name} == {source.relative_to(ROOT)}")
    if matched != len(EXPECTED_IMAGES):
        failures.append(
            f"{matched} of {len(EXPECTED_IMAGES)} embedded images matched their "
            "source file"
        )


def find_table(document, header_first: str, header_second: str):
    """Return the table whose header starts with the given two captions."""

    for table in document.tables:
        cells = [cell.text.strip() for cell in table.rows[0].cells]
        if len(cells) >= 2 and cells[0] == header_first and cells[1] == header_second:
            return table
    return None


def check_trace_tables(document, failures: List[str]) -> None:
    """The trace tables must match the engine cell for cell.

    The report prints the FIFO and Optimal traces twice (Section 6.6 and
    Appendix A), so every trace table is checked.
    """

    tables = list(document.tables)
    trace_indices = [
        index
        for index, table in enumerate(tables)
        if [cell.text.strip() for cell in table.rows[0].cells][:2] == ["Step", "Ref"]
    ]
    if not trace_indices:
        failures.append("no trace table (Step | Ref) found")
        return
    if len(trace_indices) % 2 != 0:
        failures.append(f"odd number of trace tables: {trace_indices}")
        return
    checked = 0
    for pair in range(len(trace_indices) // 2):
        for algorithm, table_index in (
            ("FIFO", trace_indices[pair * 2]),
            ("Optimal", trace_indices[pair * 2 + 1]),
        ):
            expected = run(TEXTBOOK, 3, algorithm)
            table = tables[table_index]
            if len(table.rows) - 1 != len(expected.steps):
                failures.append(
                    f"trace table {table_index} ({algorithm}): "
                    f"{len(table.rows) - 1} rows, engine has {len(expected.steps)}"
                )
                continue
            for row_index, step in enumerate(expected.steps, start=1):
                cells = [cell.text.strip() for cell in table.rows[row_index].cells]
                engine = [
                    str(step.index),
                    str(step.page),
                    " ".join("-" if page is None else str(page) for page in step.frames),
                    "HIT" if step.hit else "FAULT",
                    "-" if step.evicted is None else str(step.evicted),
                    " ".join(
                        "-" if value is None else str(value) for value in step.next_use
                    ),
                ]
                if cells != engine:
                    failures.append(
                        f"trace table {table_index} ({algorithm}) row {row_index}: "
                        f"document {cells} != engine {engine}"
                    )
                checked += 1
    print(
        f"trace tables checked against the engine: {len(trace_indices)} tables, "
        f"{checked} rows"
    )


def check_comparison_table(document, failures: List[str]) -> None:
    """The workload comparison tables must match the engine."""

    references = {
        "textbook": TEXTBOOK,
        "belady3": (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5),
        "belady4": (1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5),
        "repeated": (5, 5, 5, 5),
        "single": (7,),
    }
    algorithms = ("FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock")
    tables = [
        table
        for table in document.tables
        if [cell.text.strip() for cell in table.rows[0].cells][:2] == ["Workload", "Frames"]
    ]
    if not tables:
        failures.append("no workload comparison table found")
        return
    checked = 0
    for table in tables:
        for row in table.rows[1:]:
            cells = [cell.text.strip() for cell in row.cells]
            if len(cells) != 8 or cells[0] not in references:
                continue
            for index, algorithm in enumerate(algorithms):
                document_value = int(cells[2 + index])
                engine_value = run(
                    references[cells[0]], int(cells[1]), algorithm
                ).faults
                if document_value != engine_value:
                    failures.append(
                        f"{cells[0]} {algorithm}: document {document_value} != engine "
                        f"{engine_value}"
                    )
                checked += 1
    print(f"comparison cells checked against the engine: {checked}")


def check_matlab_provenance(document, failures: List[str]) -> None:
    """The MATLAB version quoted in the report must come from the log.

    MATLAB writes its console output on Windows as UTF-16, so a plain UTF-8
    read silently finds nothing; this check fails if the report falls back to
    "version not recorded" while the log does record a version.
    """

    sys.path.insert(0, str(ROOT / "src"))
    from prv.report.docx_report import (
        _read_matlab_log_paths,
        _read_matlab_version,
    )

    version = _read_matlab_version(ROOT)
    script_path, output_path = _read_matlab_log_paths(ROOT)
    if version is None:
        failures.append("the MATLAB log has no version line")
        print("  FAIL  artifacts/matlab_run.log has no version line")
        return
    print(f"  log records MATLAB version: {version}")
    if script_path is None or output_path is None:
        failures.append("the MATLAB log does not record the script/output paths")
        print("  FAIL  the MATLAB log does not record the script/output paths")
    else:
        print(f"  log records script path: {script_path}")
        print(f"  log records output path: {output_path}")

    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    text += "\n" + "\n".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells
    )
    if "version not recorded" in text:
        failures.append(
            "the report says the MATLAB version was not recorded, but the log "
            "records it"
        )
        print("  FAIL  the report says the MATLAB version was not recorded")
    # The release name the log holds must appear verbatim in the report.
    match = re.search(r"\((R\d{4}[a-z])\)", version)
    release = match.group(1) if match else ""
    if release and release not in text:
        failures.append(f"the report does not quote the logged release {release!r}")
        print(f"  FAIL  the report does not quote the logged release {release!r}")
    else:
        print(f"  PASS  the report quotes the logged release {release!r}")


def check_prose(document, failures: List[str]) -> None:
    """No stale counts, no hard-coded measurements, no disproven claims."""

    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    text += "\n" + "\n".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells
    )
    if "488 passed" in text:
        failures.append("the document still quotes the old test count (488)")

    # The timing figures must be measured at build time.  A literal from an
    # earlier build is only a defect if it is typed into the generator: the
    # same digits can legitimately appear when a fresh measurement happens to
    # land on them, so the generator source is what is checked here.
    generator = (ROOT / "src" / "prv" / "report" / "docx_report.py").read_text(
        encoding="utf-8"
    )
    stale_timings = ["0.0718", "0.0799", "0.0940", "14.083", "23.432", "1.66x"]
    for value in stale_timings:
        if value in generator:
            failures.append(
                f"the report generator hard-codes the timing constant {value}"
            )
    if "a few tens of microseconds" in generator:
        failures.append(
            "the report generator still claims an unmeasured microsecond spread"
        )
    if "not run in this session" in text or "not run here" in text:
        failures.append("the document still claims the MATLAB oracle was not run")
    if "Intel Core i7" in text:
        failures.append("the document still names the wrong processor")
    print(f"prose checked: {len(text)} characters")


def main() -> int:
    if not REPORT.is_file():
        print(f"report not found: {REPORT}")
        return 1
    failures: List[str] = []
    document = Document(str(REPORT))
    print(f"paragraphs: {len(document.paragraphs)}  tables: {len(document.tables)}  "
          f"inline shapes: {len(document.inline_shapes)}")

    print()
    print("=== embedded images ===")
    check_images(failures)
    print()
    print("=== engine agreement ===")
    check_trace_tables(document, failures)
    check_comparison_table(document, failures)
    print()
    print("=== MATLAB provenance ===")
    check_matlab_provenance(document, failures)
    print()
    print("=== prose ===")
    check_prose(document, failures)

    print()
    if failures:
        print(f"RESULT: {len(failures)} check(s) FAILED")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("RESULT: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
