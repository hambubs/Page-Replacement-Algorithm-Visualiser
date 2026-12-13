# Comp Arch Project — Page Replacement Algorithm Visualiser

Python desktop visualiser for an MSc DFIS Computer Architecture activity. It
models a fixed-size physical-memory frame set and compares six page-replacement
algorithms on a user-supplied reference string:

- Required by the assignment sheet: FIFO, LRU, Optimal.
- Extra depth: LFU, MRU, Clock (second chance).

The application shows a step-by-step frame grid, a page-fault table, an event
timeline, summary statistics and four comparison charts. The simulation engine
is independent of the PyQt5 interface and is covered by pytest tests.

## Requirements

- Windows with Python 3.13 (`python` on PATH).
- PyQt5, matplotlib, python-docx, Pillow. Pytest is used for development.

```text
python -m pip install -r requirements.txt
```

## Run the desktop app

```text
python run_app.py
```

## Run the tests

```text
python -m pytest -q
```

## Generate the evidence and report

```text
python tools/make_architecture_diagram.py
python tools/make_charts.py
python tools/capture_screenshots.py
python tools/verify_screenshots.py
python tools/make_report.py
```

Charts used in the report are written to `artifacts/charts/`, screenshots to
`artifacts/screenshots/`, and the report to `artifacts/reports/`.

`tools/verify_screenshots.py` reads the captured PNGs back and checks the
claims the report makes about them (all thirteen step rows, all six comparison
rows and all six fault-ledger rows are visible, the expected colours are
present, no scrollbar groove is painted off-palette). The capture itself
asserts that both comparison charts and all five statistic tiles are visible
and wholly inside the captured window, and fails otherwise.

`tools/make_report.py` builds the DOCX and then re-opens it with
`tools/verify_report.py`, which checks the embedded images against their
source files, the trace tables and the workload fault matrix against
`prv.engine.run`, the expected-vs-actual test-case table against
`samples/expected_faults.csv`, the figure numbering, the viva question count
and the MATLAB provenance; the build fails if any check fails.

If you change the interface, re-run the capture and the report build before
running the tests: `tests/test_evidence_tools.py` fails when the committed
evidence no longer matches the code.

## MATLAB cross-check oracle

`tools/matlab_oracle.m` is an independent MATLAB re-implementation of all six
policies. It resolves its own paths, so it can be run from anywhere:

```text
matlab -batch "run('tools/matlab_oracle.m')"
```

Run it from the repository root; the script resolves the project root from its
own location, so it finds `samples/workloads.csv` and `artifacts/` wherever
the repository was cloned.

It writes `artifacts/matlab_oracle.csv`, which `tests/test_matlab_oracle.py`
compares against the Python engine row by row. The script prints the MATLAB
version, the script path and the output path, so the captured console output
in `artifacts/matlab_run.log` records exactly which run produced the CSV.
(MATLAB writes UTF-16 on Windows; the transcript in the repository is stored
as UTF-8 with the same text so that it stays readable in a diff, and the
report's reader accepts either encoding.)

## Project layout

```text
Comp Arch Project/
├── src/prv/            simulation engine, algorithms, theme, Qt interface, charts, DOCX report
├── tests/              golden values, invariants, properties, cross-check, MATLAB parity, evidence checks
├── tools/              diagram, charts, screenshot capture + verification, report build + verification, packaging, MATLAB oracle
├── samples/            bundled workloads and expected fault counts (the authority for fault counts)
├── notebooks/          Jupyter demonstration of the same engine, executed with its outputs saved
├── docs/               architecture / block diagram
└── artifacts/          committed evidence: charts, screenshots, CSVs and the built DOCX report
```

`artifacts/` and `docs/` hold generated files, but they are committed on
purpose: the report embeds them and `tools/verify_report.py` hashes each
embedded image against its source file, so the evidence in the repository is
the evidence in the report.

Everything else that a working copy produces — `__pycache__/`,
`.pytest_cache/`, editor folders and `dist/` — is ignored by `.gitignore` and
is not part of the published repository.

## Package the submission

```text
python tools/package_submission.py
```

Writes `dist/Comp_Arch_Project_Submission.zip` containing the source, tests,
tools, samples, executed notebook, documentation, charts, screenshots and the
DOCX report. The ZIP is ignored by git: this repository is itself the
submission, and the ZIP is just a portable copy of it.

## Honest status

The simulation engine and the automated tests are the authority for the fault
counts, and the evidence pack has been generated on this machine:

- `python -m pytest -q` — 517 passed, 1 skipped (the skip is a tab-caption
  raster comparison that cannot run on the offscreen Qt platform; its
  structural check still runs).
- `artifacts/matlab_oracle.csv` — 30 rows written by MATLAB R2026b Update 1
  (version 26.2.0.3433840) via `tools/matlab_oracle.m`, captured in
  `artifacts/matlab_run.log`; every row agrees with the Python engine.
- `artifacts/contrast_report.csv` — 19 of 19 required colour pairs pass
  WCAG AA normal (4.5:1); two optional legacy-token pairs are documented
  failures in the report.
- `artifacts/screenshots/` (6, captured at 1280 x 1000),
  `artifacts/charts/` (4) and `docs/architecture_diagram.png` (1) — generated
  by the commands above and checked by `tools/verify_screenshots.py`.
- `artifacts/reports/` — the DOCX report, rebuilt by `tools/make_report.py`
  and verified against the code by `tools/verify_report.py`.

What remains UNVERIFIED is stated explicitly in the report's verification
status table: the MATLAB oracle covers the six policies on the five bundled
workloads only, and the wall-clock timings are a property of this machine
rather than of the algorithms.
