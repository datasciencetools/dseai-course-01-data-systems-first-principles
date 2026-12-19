> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the fares tile: notes for Dana

## What the dashboard calls

    python <this folder>/fares.py

It prints the average fare per trip, the trip count, three lines saying what was counted, then one
line per pickup date (`date  trips  avg_fare`, 365 lines for 2025). Exit code 0.

- `--format json` — the same numbers as one JSON object (for a chart component); `--format csv` — the daily rows only.
- `--rule all` — every row as exported (see Decision 1).
- `--check` — re-reads all the CSVs in one independent query and compares with the cache (about 3 s here).

## Two things I need you to decide

**1. Which rows are "trips". The answer moves the headline by $1.72.**

| rule | trips | average fare |
|---|---|---|
| `valid` (what the tile shows now) | 45,873,948 | **$20.14** |
| `all` (every row, as the ticket literally says) | 48,722,573 | **$18.42** |

The export is not one row per trip:

- 2,848,620 rows (5.8 %) have a **negative fare**, all from VendorID 2. About 717,000 of them mirror a
  positive row with the same pickup, drop-off and amount (a reversal and its twin); about 2.05 million
  are small negatives (around −$4) on rows with no payment type and no passenger count.
- 5 rows are **meter errors**: fares of $46,263.88 to $863,372.12. One of them alone puts 20 January's
  average over all rows at $27.96 (about $18.38 without that one row; $20.04 under `valid`) — the chart
  would show a spike that never happened.

I chose `valid` as the default (fare from $0 to $5,000; the highest believable fare in the year is
$3,237, the next one up is $46,264), and the tile prints the rule and the other figure under the number,
so nobody reads $20.14 without seeing $18.42 exists. If you want the literal reading, set
`DEFAULT_RULE = "all"` at the top of `fares.py` — no rebuild needed.

What I did NOT do: under `valid`, the positive twin of a reversed charge still counts as a trip (about
717,000 rows, 1.6 %). If a reversal means "this trip did not happen", they should come out too; that
needs the vendor's word on what a negative row means, and a slightly bigger per-file read. Say so and
I will add it.

**2. December looks different from the rest of the year — please ask the vendor before the chart is trusted.**

The December file has 48,175 negative-fare rows where every other month has 144,000 to 395,000, and
its rows without a payment type average $27.67 against $9.25 in November. The monthly average steps
from $19.61 (November) to $22.76 (December) under `valid`, and from $17.12 to $22.22 under `all`.
That is a change in how the export is written, a real fare change, or both; I cannot tell from the
files. The chart will show a step on 1 December either way.

## Why it is built this way

The 12 files are 5 GB and 49 million rows. Reading them takes about 3 s on all cores of this machine.
I do not know whether the dashboard runs the script once per refresh or once per open browser; if it
is per browser, that is 40 full reads every five minutes for numbers that change once a month. So:

- Each CSV is read **once**, into a per-day summary (`cache/files/<name>.json`, 60 KB in total).
- Every call lists the folder and compares each file's size and modification time with what its summary
  was built from. Nothing changed (the normal case): it adds up the summaries — **0.04 s**, standard
  library only, DuckDB not even imported. 40 calls at once: 0.4 s in all.
- A new or changed file is read by **one** call (a lock); the other 39 answer from what is there instead
  of reading the same file. About 0.5 s per file, 4 threads, 2 GB memory cap. First build: 5.5 s.
- A file modified in the last 60 seconds is left for the next call (it may still be copying); the tile
  says `WARNING: … not counted yet` meanwhile.
- A file that cannot be read (wrong header, cut short) is a `WARNING:` line in the tile and on stderr;
  the other months still show. A re-sent month replaces its earlier version; a removed file leaves the totals.
- Sums are kept in whole cents, so the numbers are identical whichever call computes them.
- A missing month, or a day with no trips inside the period, prints a `WARNING:`.

No database server, no scheduler, nothing to start: the script and its `cache/` folder (safe to delete;
it is rebuilt on the next call). The data folder is only ever read.

## Checked

- `fares.py --check`: both rules agree with a from-scratch scan of all 12 files, for all 365 days.
- `test_fares.py` (9 cases on tiny hand-counted files: the rule, new file, file still arriving, re-sent
  file, unreadable file, missing month, removed file, 40 calls at once). Run: `python test_fares.py`.

## Smaller things to know

- **"2025 so far"**: the tile shows pickup dates in 2025 only. All twelve months are already there, so the
  number will stop moving. If a 2026 file lands in this folder it is read but not shown, until the tile
  is called with `--year 2026` — tell me what the tile should do in January.
- A day is the **pickup** date; a trip found in the next month's file (about 200 a year) is counted on its
  own day. 29 rows with pickup dates in 2007–2009, 2024 are left out and counted in the footnote.
- The default text output is 376 lines. If the tile only has room for the two numbers and the chart
  reads its own feed, use `--format json` (fields `avg_fare`, `trips`, `days`, `warnings`).
- The script needs write access to its own `cache/` folder, under whichever user the dashboard runs as.
- The disk holding the data is 98 % full (7.4 GB free). The cache needs kilobytes, but next month's
  400 MB file needs room.
- Not handled: a file that the vendor delivers slowly over more than a minute between writes would be
  read half-way and then re-read once complete (the numbers self-correct; the one cut-off file I tried
  was refused with a warning rather than counted, but I would not rely on that for every cut). If the vendor can write to a temporary name and rename, that closes it.
