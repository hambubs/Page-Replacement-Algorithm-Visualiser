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
python tools/capture_screenshots.py
python tools/make_report.py
```

Charts used in the report are written to `artifacts/charts/`, screenshots to
`artifacts/screenshots/`, and the report to `artifacts/reports/`.

## MATLAB cross-check oracle

`tools/matlab_oracle.m` is an independent MATLAB re-implementation of all six
policies. It resolves its own paths, so it can be run from anywhere:

```text
matlab -batch "run('C:/Users/sahil rai/Downloads/Comp Arch Project/tools/matlab_oracle.m')"
```

It writes `artifacts/matlab_oracle.csv`, which `tests/test_matlab_oracle.py`
compares against the Python engine row by row.

## Project layout

- `src/prv/` — simulation engine, algorithms, theme, Qt interface, charts, DOCX report.
- `tests/` — hand-traced golden values, invariants, validation, contrast, MATLAB parity.
- `tools/` — architecture diagram, screenshot capture, report assembly, MATLAB oracle.
- `samples/` — bundled workloads and expected fault counts.
- `notebooks/` — Jupyter demonstration of the same engine.

## Honest status

The simulation engine and automated tests are the authority for the fault
counts. Physical demonstration, the DOCX report and MATLAB parity must be
regenerated and checked before submission; intermediate claims are marked
UNVERIFIED until those commands have run.
