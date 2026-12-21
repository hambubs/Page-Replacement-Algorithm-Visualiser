# Page Replacement Algorithm Visualiser

**MSc DFIS — Computer Architecture activity**  
**Student:** Sahil Thanveer Rai  
**Register number:** 26MSDFR022

A Python/PyQt5 desktop project that compares page-replacement policies for a fixed set of memory frames. It accepts a reference string, runs the selected policy, and shows the frame contents, page hits, page faults, evicted pages, charts and a summary.

The project implements:

- **FIFO** — evicts the page that was loaded first
- **LRU** — evicts the least-recently used resident page
- **Optimal** — evicts the resident page whose next use is furthest in the future
- **LFU, MRU and Clock** — additional comparisons for depth

## What the project demonstrates

A page fault occurs when the referenced page is not in memory. If every frame is already occupied, the replacement policy chooses a resident page to evict.

Given:

```text
Reference string: 7 0 1 2 0 3 0 4 2 3 0 3 2
Frames:            3
Policy:            FIFO
```

the FIFO result is **10 page faults and 3 hits**. The interface can also step through the run and display every frame state.

## How it works

The project has three small layers:

1. **Algorithms** — `src/prv/algorithms.py` defines each replacement policy.
2. **Simulation engine** — `src/prv/engine.py` loads pages, records hits/faults, calls the policy when a frame is full and returns every step.
3. **PyQt5 interface** — `src/prv/ui/main_window.py` provides input controls, the step table, frame grid, timeline, comparison charts and summary.

The core engine loop is conceptually:

```python
for index, page in enumerate(reference):
    if page in frames:
        record_hit(page)
    else:
        record_fault(page)

        if None in frames:
            load_into_empty_frame(page)
        else:
            victim = policy.choose_victim(frames)
            evict_and_load(victim, page)
```

Each policy implements a victim-selection method. For example, FIFO keeps a queue of resident pages and evicts the first one that entered memory.

```python
class FifoPolicy:
    def choose_victim(self, frames):
        return frames.index(self.queue[0])
```

## Assignment deliverables

| Deliverable | Evidence in this repository |
|---|---|
| Working Python simulation | `run_app.py`, `src/prv/` |
| Frame model and reference-string input | `src/prv/engine.py`, `src/prv/ui/main_window.py` |
| FIFO, LRU and Optimal implementations | `src/prv/algorithms.py` |
| Page-fault table | Final report: Appendix A / Table 9 |
| Page-fault chart | `artifacts/charts/faults_per_algorithm.png` |
| Architecture / block diagram | `docs/architecture_diagram.png` |
| Test inputs and expected outputs | `samples/workloads.csv`, `samples/expected_faults.csv` |
| Tested implementation | `tests/test_simulation.py` |
| Screenshots of the running app | `artifacts/screenshots/` |
| Functional/performance analysis and limitations | Final report |
| Final report | `artifacts/reports/Page_Replacement_Algorithm_Visualiser_Report.docx` |
| Viva preparation | Final report: Appendix B |

## Run the application

Windows, Python 3.13:

```powershell
python -m pip install -r requirements.txt
python run_app.py
```

The application requires PyQt5, matplotlib and python-docx.

## Run the test cases

The tests use the bundled workload and fault-count files. They are deliberately small and relate directly to the assignment:

```powershell
python -m pytest -q
```

The test file is `tests/test_simulation.py`:

- all five bundled workloads
- all six policies
- 30 expected-vs-actual fault counts
- the textbook workload, the FIFO step-4 eviction and the Optimal tie-break
- the FIFO Belady-anomaly case
- a repeated-page case

## Rebuild the evidence

```powershell
python tools/make_architecture_diagram.py
python tools/make_charts.py
python tools/capture_screenshots.py
python tools/make_report.py
```

## Project structure

```text
src/prv/       engine, algorithms, Qt interface, charts and report generator
tests/         assignment test inputs and expected outputs
samples/       workloads and expected page-fault counts
tools/         artifact-generation scripts
artifacts/     charts, screenshots and the built DOCX report
docs/          architecture / block diagram
```

## Limitations

- Optimal replacement needs the complete reference string in advance and is therefore an offline reference policy, not a typical real-time OS policy.
- The UI is a fixed-frame visual model; it does not model physical memory address translation or disk I/O.
- LFU, MRU and Clock are additional comparisons and use the tie-break rules documented in the report.
- Timing varies between machines and the performance figures are not a policy ranking.
