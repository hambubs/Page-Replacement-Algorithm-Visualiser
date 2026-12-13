"""Build the submission zip from the tracked files and the generated evidence.

Run from the repository root::

    python tools/package_submission.py

The archive mirrors the repository (minus git internals and caches) and adds
the generated evidence under ``artifacts/``.  It is written to ``dist/`` at the
repository root, which is git-ignored: the zip is a submission artefact, not a
source file.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
ARCHIVE = DIST / "Comp_Arch_Project_Submission.zip"

#: Directories copied wholesale, in the order they should appear in the zip.
INCLUDE_DIRS = ("src", "tests", "tools", "samples", "notebooks", "docs", "artifacts")

#: Single files copied from the repository root.
INCLUDE_FILES = (
    "README.md",
    "requirements.txt",
    "requirements-dev.txt",
    "run_app.py",
    ".gitignore",
    ".gitattributes",
)

#: Never copied, wherever they appear.
EXCLUDED_NAMES = {"__pycache__", ".pytest_cache", ".ipynb_checkpoints"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".tmp"}


def _is_excluded(path: Path) -> bool:
    if any(part in EXCLUDED_NAMES for part in path.parts):
        return True
    return path.suffix in EXCLUDED_SUFFIXES


def _collect() -> List[Path]:
    files: List[Path] = []
    for name in INCLUDE_FILES:
        candidate = ROOT / name
        if candidate.is_file():
            files.append(candidate)
        else:
            raise FileNotFoundError(f"missing required file: {candidate}")
    for directory in INCLUDE_DIRS:
        base = ROOT / directory
        if not base.is_dir():
            raise FileNotFoundError(f"missing required directory: {base}")
        for path in sorted(base.rglob("*")):
            if path.is_file() and not _is_excluded(path):
                files.append(path)
    return files


def main() -> int:
    files = _collect()
    DIST.mkdir(parents=True, exist_ok=True)
    if ARCHIVE.exists():
        ARCHIVE.unlink()
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            arcname = Path("Comp_Arch_Project") / path.relative_to(ROOT)
            zf.write(path, arcname.as_posix())
    total = sum(path.stat().st_size for path in files)
    with zipfile.ZipFile(ARCHIVE) as zf:
        bad = zf.testzip()
        members = len(zf.namelist())
    print(f"files   : {len(files)}")
    print(f"raw     : {total:,} bytes")
    print(f"archive : {ARCHIVE} ({ARCHIVE.stat().st_size:,} bytes, {members} members)")
    if bad is not None:
        print(f"archive integrity check FAILED at {bad}")
        return 1
    print("integrity: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
