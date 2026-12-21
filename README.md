# Page Replacement Algorithm Visualiser

A Python/PyQt5 desktop project that compares FIFO, LRU and Optimal page replacement, with LFU, MRU and Clock available as extra comparisons.

## What the project does

The user enters a page-reference string and a frame count. The application then displays a frame grid, page faults, evicted pages, a step-by-step table, summary statistics and charts.

```text
Reference string: 7 0 1 2 0 3 0 4 2 3 0 3 2
Frames: 3
```

## How it works

The simulation engine (`engine.py`) processes each reference in order:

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

The replacement policies are in `algorithms.py`. The Qt interface is in `main_window.py`, `widgets.py` and `theme.py`. Chart rendering is in `charts.py`.

## Files

| File | Purpose |
|---|---|
| `run_app.py` | Starts the application |
| `engine.py` | Reference-string simulation loop |
| `algorithms.py` | FIFO, LRU, Optimal, LFU, MRU and Clock |
| `models.py` | Step and result data |
| `validation.py` | Input validation |
| `main_window.py` | PyQt5 interface |
| `charts.py` | Page-fault charts |
| `workloads.csv` | Test reference strings |
| `expected_faults.csv` | Expected page-fault counts |
| `test_simulation.py` | Assignment test cases |
| `Page_Replacement_Algorithm_Visualiser_Report.docx` | Final report |
| `faults_per_algorithm.png` | Required page-fault chart |
| `01_launch_empty.png` — `06_invalid_input.png` | Running-application screenshots |
| `cumulative_faults.png` | Cumulative-fault chart |
| `hits_vs_faults.png` | Hit/fault comparison chart |
| `faults_vs_frames.png` | Frame-count comparison chart |

## Run

```powershell
python -m pip install -r requirements.txt
python run_app.py
```

## Test

```powershell
python -m pytest -q
```

`test_simulation.py` compares the engine with the five workloads and 30 expected fault counts in `expected_faults.csv`.

## Main example

For the textbook workload with 3 frames:

| FIFO | LRU | Optimal | LFU | MRU | Clock |
|---:|---:|---:|---:|---:|---:|
| 10 | 9 | 7 | 8 | 11 | 9 |

## Limitations

- Optimal replacement needs the complete reference string in advance.
- The interface models physical frames and page faults; it does not model disk I/O or address translation.
- Timing varies by computer and is not a hardware benchmark.
