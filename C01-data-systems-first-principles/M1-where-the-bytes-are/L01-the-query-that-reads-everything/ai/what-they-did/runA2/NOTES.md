> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the "fares" tile: notes for Dana

## The command the dashboard calls

    python fares_tile.py

(from this folder, or with the script's full path). It prints the headline, then one line a day
(`date,trips,avg_fare`) for the chart. `--format json` prints the same numbers as JSON, `--format csv` only the
per-day table. `run.out` is what it printed on 2026-11-28.

Today it prints: **average fare per trip $20.15 over 45,852,334 trips**, 2025-01-01 to 2025-12-31, 365 days.

## Two things you need to decide

**1. Which rows are "a trip". This moves the headline by 9 %.** The export is not only trips:

| rows of 2025 | how many | what I did |
|---|---|---|
| negative `fare_amount` | 2,848,620 (5.8 %) | not counted |
| `fare_amount` of 0 | 21,614 | not counted |
| fare above $10,000 (five rows: $46,263 to $863,372) | 5 | not counted |
| pickup date outside 2025 (2007, 2008, 2009, 2024) | 29 | not counted |
| everything else | 45,852,334 | counted |

Averaging every row as sent gives **$18.42**; with the rule above it is **$20.15**. I chose the second as the
headline because a negative fare is not a fare a rider paid, and the script prints the other figure and every
excluded count under it so nobody is surprised. If you want the raw average, or zero fares in, say so: it is a
change at print time, no file is read again.

What I could not settle from the data, and the vendor could:
- About 717,000 of the negative rows have an exact positive twin (same vendor, times, zones, amount): they look
  like a charge and its reversal. The positive twin is counted as a trip today. If both halves should go, the trip
  count drops by about 1.6 % — that needs a different scan (I did not build it).
- The other 2.1 million negative rows have no twin; nearly all have payment type 0 and no passenger count, and many
  have a positive `total_amount`. I do not know what they are. They are left out.
- The five giant fares matter for the chart more than the headline: the $863,372 row alone would add
  about $10 to 20 January's average (some 90,000 trips that day). The limit is $10,000 (`--max-fare`, down to 1,000 without a re-scan); the 50 rows
  between $1,000 and $10,000 are counted (several are plausible 300-mile trips).

**2. What happens in January.** "2025 so far" is the default (`--year 2025`), by pickup date. When
`yellow_tripdata_2026-01.csv` lands in the same folder the tile keeps showing 2025 until the dashboard's command
says `--year 2026` — I did not make it follow the calendar because I do not know whether you want the tile to
reset to one month of data on 1 January. Files of every year in the folder are read; the year is chosen by pickup
date (a monthly file holds a few trips of the next month's first minutes).

## What I built, and why this way

- `fares_tile.py` — the script. Standard library + DuckDB, no server.
- `cache/daily.json` (25 KB) — what it keeps: per file, per pickup date, counts and sums in whole cents.
- `test_fares_tile.py` — 12 behaviour tests on small made-up files.
- `verify_against_full_scan.py` — recomputes everything with one direct query over all the CSV and compares.

The files are 5 GB and 48.7 million rows; the dashboard asks every five minutes for forty people. Reading the CSV
at each call would be about 4 seconds of all cores each time (and forty at once if the dashboard calls once per
viewer — I do not know which it does). So each monthly file is read **once**; a normal call only lists the
folder, sees nothing changed, and prints from the cache without opening a CSV:

- first call ever (all 12 files): about 4 s; a new month: under a second;
- every other call: 0.04 s; forty calls at the same moment: 0.25 s in all.

A file is re-read only when its size or modification time changes (the vendor re-sends a month), and a deleted
file's numbers go away. No cron job is needed: the first call that sees a new file reads it, under a lock, while
the other calls print the previous numbers with a note.

Sums are kept in whole cents, so the result is exact and the same at every run.

## What it does when something is off (each is a line in the output, never a silent number)

- A file modified less than 60 s ago is assumed to be still arriving and waits for the next refresh.
- A file that cannot be read (renamed columns, a torn last line) is left out with a `WARNING` naming it; the
  other months stay up. It is tried again when the file changes.
- A month with no file between January and the newest one: a `WARNING`.
- A date or fare that cannot be read: the row is counted under "unreadable", not averaged (0 today).
- A `.csv` not named `yellow_tripdata_YYYY-MM.csv` is ignored and named.

## Checks run

- `python -m unittest test_fares_tile` — 12 pass (new month, re-sent file, removed file, broken file, forty cold
  calls at once, the second call opening no CSV).
- `python verify_against_full_scan.py` — the headline, the row counts and all 365 days agree with a direct query.

One thing the tests caught: asked only for a "try to convert" of a column, DuckDB 2.0 converts inside its CSV
reader and one bad value fails the whole file. The scan query is written around that (commented there).

## Not known / not done

- I do not know what format your dashboard expects from the script. The default is readable text with a CSV block;
  if it wants JSON or only the table, add `--format json` / `--format csv`.
- If the dashboard runs as another user, it needs write access to `cache/` (or pass `--cache <folder>`; the data
  folder is never written to). `--rebuild` throws the cache away and reads everything again.
- A file whose copy stalls for more than a minute mid-way would be read partial if its cut happens to fall on a
  line end; it corrects itself when the copy finishes. If the vendor can deliver by rename, that gap closes.
- The export in the folder runs to 31 December 2025, so "so far" is the whole year today.
