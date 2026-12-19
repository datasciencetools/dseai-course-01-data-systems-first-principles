# DSEAI — start here: download the files, run them where you like

Every lesson is plain files: its notebooks (`.ipynb` — the lesson, the lab, the lab's solution) and the Python modules
they use (`.py` — the lesson's `lib/` (`lib/lesson_tools.py` and the rest), the lab's code and its pytest tests). Download them and run them on
the platform of your choice.

1. **Get the files:** `git clone https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles.git`, or **Code → Download ZIP** on the repository's
   GitHub page. Keep the whole repository together: a lesson's notebooks call the repository's `data/get_data.py`.
2. **Install:** Python 3.14 and `pip install -r requirements.txt` (the pinned packages, below).
3. **Run:** open a lesson's `.ipynb` in any Jupyter front end and run it from the top (the kernel's working folder
   must be the notebook's own folder — Jupyter and VS Code do this by default: the first code cell finds `lib/` and
   the data from there). A lab's tests are pytest files in its `lab/tests/`; its README says how to run them and what
   they check.

Each notebook starts in **sample** mode (July 2025: one month, about 67 MB of Parquet) so it runs in a few minutes;
switch its CONFIG cell to **full** for the whole year, as the videos did. A lesson that needs other files (the city's
files of 2021 to 2024) says so on its page: its notebook's CONFIG cell names its own sample — a few of those files,
whole — and fetches it (`data/DATA.md` lists every sample and its size).

*Sample mode is meant to fit a machine of about 12 GB of memory and 2 cores (lessons 5, 12 and 15 were run whole held
to that size). Full mode needs about 18 GB of memory for lesson 1 (one cell loads every column of the year's Parquet
files); its two whole-year pandas cells (about 19 GB at peak, three loads) run only where 24 GB are available to the
notebook and print SKIPPED elsewhere. Across the course, full mode needs up to about 22 GB of memory (lesson 4), up to
about 30 GB of free disk for one section of lesson 15 (it prints SKIPPED where less is free), and time: lesson 6 about an
hour and a half, lesson 15 about two hours. Each lesson's page lists what it needs, measured.*

## Step by step (Linux, or WSL on Windows)

```bash
git clone https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles.git && cd dseai-course-01-data-systems-first-principles   # or unpack the ZIP and cd into it
python3 -m venv .venv && . .venv/bin/activate          # or: uv venv && . .venv/bin/activate
pip install -r requirements.txt                         # or: uv pip install -r requirements.txt
sudo apt-get install -y strace                          # the byte counter (Debian/Ubuntu)
python data/get_data.py --sample --csv                  # July 2025 (about 67 MB + a 407 MB CSV export)
pip install jupyterlab && jupyter lab                   # or open the folder in VS Code
```

The whole year, as the videos: `python data/get_data.py --csv` (830 MB of Parquet + a 5.1 GB CSV export, which lessons
1 and 3 use), then set `DSEAI_MODE = "full"` in a notebook's CONFIG cell (or `export DSEAI_MODE=full`). Lessons 5, 8, 12
and 15 read five years in full mode (`--years 2021-2025`, 3.25 GB) and lesson 14 the year 2021 (`--years 2021`, 480 MB):
each notebook's CONFIG cell fetches what its mode needs (`data/DATA.md`).

**macOS:** the byte counter needs Linux's `strace`; use a Linux machine, container or VM. Everything else runs.

## The versions (pinned in `requirements.txt`: what the videos printed)

Python 3.14.4 · DuckDB 2.0.1 · pyarrow 26.0.1 · pandas 3.1.1 · numpy 2.5.5. Other versions usually run the notebooks,
but byte counts can differ: the bytes an engine reads are the engine's.

## Where things go

| | |
| --- | --- |
| `data/tlc/` | the downloaded files (`$DSEAI_DATA` to put them elsewhere) — never committed |
| `<lesson>/work/<mode>/` | what a notebook builds (the AI agents' systems re-built on your data, rewrites) — safe to delete |
| `<lesson>/lab/my_system/` | the system your lab notebook writes; the tests test it |

## Check everything (what CI runs)

```bash
python tools/check_repo.py      # every notebook runs whole; every lab's tests PASS on the solution, FAIL on the start
python tools/check_repo.py --clean   # the same, removing each lesson's work/ once it has passed (what CI runs)
```
