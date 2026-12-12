"""CLI entry point for building the MSc DFIS Computer Architecture report.

Run from the repository root::

    python tools/make_report.py

Writes the DOCX into artifacts/reports/, prints the absolute path and its
size in bytes, and then re-opens the saved document with
``tools/verify_report.py`` to check it against the repository.  The build
fails if that verification fails, so a report that contradicts the code
cannot be produced silently.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from prv.report import build_report  # noqa: E402 (path setup first)


def main() -> int:
    out_dir = ROOT / "artifacts" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    destination = out_dir / "Page_Replacement_Algorithm_Visualiser_Report.docx"
    written = build_report(destination, repo_root=ROOT)
    size = written.stat().st_size
    print(f"Wrote report: {written.resolve()}")
    print(f"Size: {size} bytes")

    print()
    print("Verifying the saved report against the repository ...")
    sys.path.insert(0, str(ROOT / "tools"))
    import verify_report  # noqa: E402 (import after the path is set up)

    if verify_report.main() != 0:
        print("report verification FAILED", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
