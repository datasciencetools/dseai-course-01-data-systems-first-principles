# DSEAI · Course 1 · Lesson 1 — The query that reads everything · LAB: "The next question"

**A guided build, about 50 minutes.** Start: [`dseai-C01-L01-lab.ipynb`](dseai-C01-L01-lab.ipynb).
The worked answer: [`../solutions/`](../solutions/) — open it after you have tried.

## The ticket, as you receive it

> **Ticket OPS-412 — a "fares" tile for the operations dashboard.** From: Dana (operations lead).
> Our meter vendor sends us one CSV export per month with every trip. I need two numbers on the operations
> dashboard: (1) the average fare per trip (`fare_amount`); (2) trips per day and the average fare per day (by pickup
> date), for the chart under it. The dashboard calls a script and shows what it prints. About forty people keep the
> dashboard open, and it refreshes every five minutes. A new month's file lands in the same folder at the start of
> each month. Please build it: the script the dashboard will call, and anything it needs. Python and SQL are both
> fine; we have no database server — it runs on one machine.

**Step 0a (the video's "direct it, commit what it writes unchanged").** Give the ticket above to your own coding
agent, in an empty folder, and commit what it writes, unchanged. You audit it at step 8 with
[`../ai/AUDIT.md`](../ai/AUDIT.md). The steps below run on the PROVIDED starting system, so that everyone meets the
same three defects.

The starting system answers it (the notebook's three `%%writefile` cells: `ingest.py`, `tile.py`, `averages.py`).
**It has three planted defects** — one silent correctness bug, one cost problem, one reliability gap. Then the
analysts' NEXT question arrives: averages of other columns, which must read under a budget you set from a measurement.

**What the system must do (the tests hold each of these).** `ingest(vendor_dir, store_dir)` converts the vendor's
files into `store_dir/trips/*.parquet` (each month's files named after its CSV), keeps every column of the vendor's
and every value of every trip (as DuckDB's `read_csv` reads the vendor's file: an empty field is NULL — that is a
typing decision, and the lab's; a column's name may change case, nothing else), refreshes what the tile reads, and
returns a report: `{"ingested": [...], "skipped": [...], "refused": [...], "new_columns": {file: [columns]}}` (a
file may be given by its name or its path).
- A file still being written (no final newline — cut mid-line, or inside its last field) is not taken, is named in
  the report by its file name, stays where the vendor put it, and is taken once it is whole. Sent again under the
  name of a month the store already holds, it leaves that month as it was. The ingest never adds, moves, removes or
  changes a file in the vendor's folder.
- A file with a column it does not know is either refused (named in `refused`; the trips in the store's `trips/`
  unchanged — a month may be written again with the same trips) or
  kept with that column's values on their own trips and named in `new_columns`.
- A file with a line that does not parse — a value that is not of its column's type, in any column (a number that
  is not whole in a whole-number column is one: a cast would round 1.5 to 2); a field missing; a field too many that
  holds a value — is refused loudly (an exception, or named in `refused`; `trips/` and the tile unchanged), or taken —
  with every line or without that one — AND named in the report outside `ingested`, under a key that does not also
  name the files it takes clean, every other value of the file as sent, that line's column included: never a line or a value changed
  in silence. The same when it comes under the name of a month the store already holds: refused, that month stays as
  it was. (The tests try ten kinds: eight values not of their column's type, in six columns, two of them a fraction
  in a whole-number column; a field missing; a field too many.) Not asked here: an EMPTY field after the last column (a trailing comma:
  no value in it) may be taken; and the spellings `inf`, `1e999` and `nan` in a decimal column are numbers to
  DuckDB's `read_csv` (infinity, not-a-number) — the tests do not send them, and the worked solution takes them.
- A month the vendor sends again with other content — fewer trips; the same size with its last trip's fare changed;
  or, later, as it first was — replaces the one in the store, every time, whatever its time stamp says (a copy may
  keep an old one: `cp -p`, `rsync -t`).

`tile(store_dir)` returns `{"average_fare": total fare over the trips, rounded to cents, "days": [{"day":
"YYYY-MM-DD", "trips", "average_fare"}, ...]}`, one entry per pickup date in date order, and nothing that changes
between two refreshes of the same store. `averages(store_dir, columns)` returns `{column: its average over EVERY trip
of the store it is given}` — SQL's `avg`: a NULL is left out, never counted as a zero — reading from that store (not
a copy kept elsewhere), the same way whether it is measured or not, and under the byte budget.

**Before you pick a reader:** the byte counter cannot see what a process touches through a memory map, so it counts a
mapped store file WHOLE. That is a rule of the instrument, not a measure of cost. polars' own Parquet reader (2.2.0)
maps each file for a moment to plan and then reads the column chunks with `pread`; pyarrow and pandas map only when
asked (`memory_map=True`). All of them fail the budget as the counter counts. They pass without a map: DuckDB;
pyarrow or pandas as they come; polars over pyarrow —
`pl.scan_pyarrow_dataset(pyarrow.dataset.dataset(f"{store_dir}/trips", format="parquet"))`, or
`pl.read_parquet(file, columns=..., use_pyarrow=True, memory_map=False)` for each file.

**What this starting system is.** It was written for this lab in the shape of the trial agents' answers
([`../ai/what-they-did/`](../ai/what-they-did/), [`../ai/TRIALS.md`](../ai/TRIALS.md)); it is not one agent's output.
Of its defects: the cost problem is one a trial agent really made — the lab's helper is run D2's snippet made a
function of the columns: its question asked twice, in a `UNION ALL` of two SELECTs over the same files that EACH read
every named column, with a filter on the pickup year, under the comment "Reads only the three columns it needs" (run
D3 wrote the same filter). The headline taken as the mean of the daily averages: no trial agent did that. The
ingest that drops a new column without a word: no trial agent did that either (of the three that built a store, two
refused the file loudly and one kept the column and reported it); a line that does not parse and a file still being
written were not tried on the trial agents' systems.

## The data

The vendor's export: one CSV a month with every column — our export of the TLC's own Parquet files (`data/DATA.md`).
**Sample mode** (the default): July 2025, 3,898,963 trips, 406.6 MB of CSV. **Full mode**: the year, 5.09 GB of CSV.
`lab/next_month.py` writes the vendor's next four files from the slice's last month (150,000 of its trips: the whole
one moved one month on; the three bad ones two months on, each under the same file name in a folder of its own —
`drifted/`, `broken/`, `arriving/`), the same bytes for everyone: a whole one (the tests put it beside the slice, so that every store
under test holds two months or more), one with a 21st column (`new_fee`), one with a line that does not parse (the
text "n/a" for one fare), one cut off mid-line (still being written).

## Steps (each with a check; hints are folded in the notebook)

1. Measure one tile refresh — **check:** under 1 MB.
2. Ask the next question (the average tip) and measure it on the CSV and on the store.
3. Read the footers — the fare chunks, the footers' own size; predict, then measure the average fare.
4. The analysts' question: its floor, and what the provided helper reads.
5. Bad input: a 21st column; a file still arriving.
6. The audit: find the three defects; fix them in the `%%writefile` cells.
7. Harden: a byte budget set from a MEASURED honest query, with room.
8. The design note and the audit log — and one paragraph on what the checklist found in your own agent's system
   (step 0a).
9. Run the tests.

Each step that the video asked you to predict has a **"predict before you run"** cell: write your guess, then run the
measurement under it.

## What "done" means

- `python -m pytest -q tests` passes (from this folder; the notebook's last cell runs it). Every store the tests build
  holds the slice and the vendor's next month (two files or more, in sample mode too). The tests check: the tile's
  headline and its days against one direct query of the vendor's files; one refresh under 1 MB; the store keeps every
  one of the vendor's columns with every value (each column's values, and each trip's values together, against the
  CSV, order-free); the helper's answers to four questions — their columns asked out of alphabetical order, one of
  them on two columns with real NULLs — against one direct query each; the same four questions under a budget
  measured HERE (an honest one-pass DuckDB query, three runs, + 30 %); a file still arriving (two cuts) changes
  nothing and is taken once whole, and a cut under a stored month's name leaves that month; a new column is refused
  (`trips/` unchanged) or kept with its values and reported; a line that does not parse (ten kinds, each as a new
  month and under a stored month's name, at two places in the file) is never lost or changed in silence, a file
  taken with it is named under a key that does not also name the files taken clean, and keeps every other value; a month sent again, changed, is taken —
  four times: fewer trips, the same size with its last trip changed, back as it first was, and with a time stamp
  older than the first — and the tile and the helper then answer from the files as they now are; around every ingest
  of bad input, each file of the vendor's folder keeps its name, size and time of change.
- **What the byte budget COUNTS** (`bytes.py`; its docstring says exactly what it sees): the bytes taken out of the
  files under the store it is given, whatever their names — what read calls returned (`read`, `pread64`, `readv`,
  `preadv`, `preadv2`), what a kernel copy moved out (`sendfile`, `copy_file_range`, `splice` — `shutil.copyfile`
  uses them), any file mapped into memory counted whole and a map grown later (`mremap`) too (the counter cannot see
  which pages a map touched), and reads through another name of the same file (a hard link that still exists when the
  command ends, `/proc/self/fd`).
- **What it does NOT see:** a separate copy kept outside the store (made earlier, by `cp --reflink`, which copies no
  byte, or reached through a link inside the store that points outside it), a hard link to a store file made, read
  and removed again during the run, reads through io_uring, or a helper that
  behaves one way while it is traced and another way when it is not. The rule is that a helper answers from the store
  it is given, the same way every time.
- **What it refuses:** what costs bytes — the same columns read twice, a filter on a column the question does not
  need, columns the question never named, every column copied or loaded first — and any reader that reads more than
  30 % above DuckDB's one pass, even one that reads only the named columns once (plain Python file objects did,
  measured). It ALSO refuses — by the counter's rule, not by cost — any reader that maps a store file ("Before you
  pick a reader", above). Measured on the sample store (July and the next month's 150,000 trips) with its pages dropped from the
  cache first, then counted in the cache after the reader ran (an upper bound: it includes the kernel's read-ahead),
  three runs each: a polars 2.2.0 lazy scan of fare and tip brought in 26.5 to 26.8 % of the files and pyarrow with
  `memory_map=True` 21.9 %, where DuckDB's one pass brought in 26.2 to 27.8 % — the same cost, refused all the same,
  because the counter cannot tell such a reader from one that reads everything through its map.
- **What it does NOT hold:** the SHAPE of the question. Asked once per column, each column read once, a question
  reads each column's chunks once and the footers once more per ask — measured on the year's store, a DuckDB subquery
  per column read FEWER bytes than the one pass for fare and tip (131 against 140 to 144 MB) and about 6 % more for
  tip and tolls (65.6 against 62.1 MB): well inside the room. Such a helper passes or fails by its bytes alone, and
  that is the rule: the lesson's one quantity is bytes.
- On the starting system, 22 of the 25 tests FAIL. That is the starting point.
- Your notebook holds the design note (the layout chosen, what it costs, when rows win) and the audit log (each
  defect and how you caught it).

## Needs

Linux with `strace` (`apt-get install strace` on Debian/Ubuntu) — the byte counter is `bytes.py`. See
`START-HERE.md` at the repository's root. Measured on our machine (2026-12-04): the tests take about a minute in sample
mode (about seven minutes in full mode) and write about 1.2 GB (9.6 GB in full mode) under the pytest
temporary folder; pytest keeps its last three runs, so up to about 3.6 GB (29 GB in full mode). Memory in full
mode, measured on the tests' previous version (23 tests, a next month of 50,000 trips; not measured again): the
largest process the tests start peaked at 3.2 GB resident (all of them together, their anonymous memory: at
most 3.1 GB; with the page cache the run's memory group reached 11.9 GB, which the machine can give back).
