# DSEAI · Course 1 · Lesson 3 — Types and encodings · LAB: "One change, one number"

**A guided build, about 50 minutes.** Start: [`dseai-C01-L03-lab.ipynb`](dseai-C01-L03-lab.ipynb).
The worked answer: [`../solutions/`](../solutions/) — open it after you have tried.

## The ticket, as you receive it

> **Ticket OPS-431 — the trips store is slow, and it keeps growing.** From: Dana (operations lead).
> Our analysts query the 2025 trips from this store, one Parquet file a month. It is written by this loader, which
> runs when the meter vendor's monthly CSV lands. Analysts say a question about one day takes about as long as a
> question about the whole year, and the storage line on our bill keeps growing. The analysts use DuckDB.
> Please fix it: a new loader, and the store it writes, in your folder.

The store is written by `legacy_load.py` (pandas' defaults: the times become TEXT). A new loader was written **for
this lab, in the shape of the trial agents' answers** (the notebook's `%%writefile` cell: `my_system/load.py`), **with
three planted defects** — a silent correctness bug, a cost problem, a reliability gap. None of the six trial agents
made any of the three (`../ai/TRIALS.md`); what they really did — a saving claimed and never measured — is steps 4
and 5. And you keep a LADDER: retype and re-encode four columns, one change at a time, and
state what each change bought.

## The data

The vendor's CSV (our export of the TLC's Parquet files: `data/DATA.md`). **Sample mode** (the default): July 2025,
3,898,963 trips, 406.6 MB of CSV; the one-day question asks for 14 July. **Full mode**: the year; it asks for 14 March,
as the video. `bad_file.py` writes the vendor's next file with one fare keyed as "12.5O" — the same bytes for everyone.

## Steps

1. The store as it is: its types; what one day (with a cast) reads against the whole period.
2. One column, three encodings. **Predict** the dictionary's size.
3. The new loader (as you receive it): run it; measure its store and the day.
4. **Predict** what narrowing the payment type alone saves; measure it.
5. The ladder: typed → ZSTD → sorted, each column's size and the day's bytes; write what each change bought.
6. The audit: the three defects; fix them in the `%%writefile` cell.
7. Harden: a test on the type. Run the tests.

## What "done" means

- `python -m pytest -q tests` passes (from this folder; the notebook's last cell runs it). The tests check: no value
  of any column changed, and no row either (each column's values summed as hashes, and each row whole, against the
  legacy store); every row is there; every file is loaded (in sample mode the tests also write July's real trips as
  TWO vendor files and load them); both times are timestamps, with no time zone (the vendor's are wall-clock times);
  one day, as the analysts write it, reads under a budget measured HERE (the legacy store retyped, ZSTD, sorted:
  + 50 %); a file that does not fit the schema is refused — named in the report's "refused", nothing of it written —
  with a bad value tried in four columns (the fare, a tip, the pickup time, the passenger count); and a second run,
  after the vendor sends a month again, leaves the store holding exactly that month's rows.
- On the provided loader, 8 of the 11 tests FAIL (pytest counts each of the four bad values and each of the two times as a test). That is the starting point.
- The ladder's "what each change bought", written from your own numbers.

## Needs

Linux with `strace` (`apt-get install strace` on Debian/Ubuntu). See `START-HERE.md`. The tests write
about 1 GB (measured: 0.95 GB) under `$TMPDIR` in sample mode (the stores they build, and the month as two files).
