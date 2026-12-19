> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the "fares" tile: notes for Dana

## Short version

- The dashboard calls **`python fares_tile.py`** (add `--format json` if the chart wants JSON).
- **Each refresh reads 10,392 bytes** — one small file with one row per day — and opens no CSV.
  The same answer straight from the CSVs reads 5,090,707,349 bytes; from the converted trips, about 75 MB.
- A scheduler must run **`python ingest.py`** (hourly or daily). It is what picks up a new month's file. With nothing
  new it opens no CSV at all.
- **One thing needs your decision before the number goes on a wall: which rows count as a trip.** As the ticket words
  it (every row) the average fare is **$18.42**; without the rows that carry a negative fare it is **$20.19**. See
  "Decide", below. Until you say, the tile shows $18.42 as its headline and prints the other two beside it.

## What I built

| file | what it is |
|---|---|
| `fares_tile.py` | **the script the dashboard calls.** Reads `store/daily_fares.parquet`, prints the tile. |
| `ingest.py` | brings the store up to date with the CSV folder; run by a scheduler, never by the dashboard. |
| `query.py` | for the analysts: any SQL over all trips and all columns; prints the bytes it read. |
| `tripstore.py` | shared settings: folders, column types, the "big fare" line. |
| `selftest.sh` | a 5-second end-to-end check on small cuts of the real files. |
| `store/` | derived data, 663 MB; all of it can be rebuilt from the CSVs (`ingest.py --rebuild`, 11 s here). |

Three layers, each made from the one before:

1. **The vendor's CSVs** — untouched, read-only, the source of truth.
2. **`store/trips/<month>.parquet`** — every row and every column of each CSV, with stated types (money as exact
   decimals), sorted by pickup time, compressed: 5.09 GB of CSV becomes 695 MB. This is the layer for "other columns,
   other filters": a query reads only the columns it names, and for a date filter only the stretches of the files that
   hold those dates. Nothing was dropped or cleaned at this layer, on purpose — cleaning is a decision, and it belongs
   in the query where it can be seen and changed.
3. **`store/daily_fares.parquet`** — one row per pickup date (trips, fare total, and the counts and totals of
   negative, zero and very large fares). 369 rows, 10 KB. The tile reads only this.

Why this way: the tile's two numbers change only when a new file lands, about once a month, while the dashboard asks
about 11,500 times a day (40 viewers × every 5 minutes, if each viewer's refresh calls the script). So the work is done
once per new file and the refresh reads the finished answer. And the per-day file is built from the full-detail layer
rather than instead of it, so the analysts' later questions are not boxed in by the tile's two.

## How to run it

```
PY=python
$PY ingest.py --status        # what a run would do; changes nothing
$PY ingest.py                 # convert new or changed CSVs, rebuild the per-day file
$PY fares_tile.py             # the tile (text)        --format json | --fares positive | --year 2026
$PY query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1 ORDER BY 1"
./selftest.sh                 # prints SELFTEST OK
```

The folders are `TRIPS_CSV_DIR` and `TRIPS_STORE_DIR` (environment variables; the defaults are the ticket's folder and
`./store`). Needs Python with `duckdb` and `pyarrow`; no server.

**A new month:** the file lands, the next `ingest.py` run converts that one file (about a second) and rebuilds the
per-day file. Between the landing and that run the tile says `WARNING: not yet included (run ingest.py): <file>`.
A file the vendor sends again (other size or time) is converted again. A file changed in the last two minutes is left
for the next run, so a half-copied file is not taken. Files are written under a temporary name and renamed, so a
refresh never reads half a file; two ingests cannot run at once.

## Bytes read — measured here

| what | bytes read |
|---|---|
| one tile refresh (`fares_tile.py`) | **10,392** |
| the same two numbers asked of the trips layer | 74,993,273 (two columns of twenty) |
| the same asked of the CSVs | 5,090,707,349 (everything, every time) |
| analyst: average fare on one day (4 July) | 3,911,356 (0.56 % of the trips layer) |
| analyst: tips by payment type, December | 14,772,848 (2.1 %) |
| analyst: every column of every row | 683,517,451 (98 %) |
| `ingest.py` with nothing new | 8 KB (its own manifest); no CSV |
| `ingest.py` for one new month | that month's CSV once, about 0.4 GB |

The tile's figure is exact: the script reads the file itself and counts. `query.py`'s figures are what the process
asked the operating system for while the query ran (Linux only).

At about 11,500 refreshes a day that is roughly 120 MB a day for the tile, against about 58 TB a day if each refresh
read the CSVs.

**Could it be smaller?** Yes, a little, and I would not bother before the rule below is decided: about half of the
10 KB is the extra columns that let the tile show the three fare rules, plus the list of source files it uses for the
"new file waiting" warning. With one rule fixed it is about 5 KB.

**What I have not measured: the cloud.** These are bytes on this machine. I do not know which cloud or which pricing
applies, so check two things before next quarter: (1) whether the service has a minimum charge per query or per
request — if so, a 10 KB read is billed as that minimum, and the number of refreshes matters more than their size;
(2) that the tile's check for a new file is a folder listing there, which is billed per request, not per byte. If
either bites, the cure is the same: let the dashboard cache the script's output and call it once per refresh cycle
for everybody, not once per viewer — the answer cannot change between two ingest runs anyway.

## Decide (yours, not mine)

**1. Which rows are trips?** 2,848,620 of the 48,722,573 rows of 2025 (5.8 %) have a negative `fare_amount`, 21,614
have a fare of 0, and 55 have a fare above $1,000 (the largest: $863,372.12 on 20 January; five are above $10,000).

| rule (`--fares`) | trips | average fare |
|---|---|---|
| `all` — every row (the ticket as written; today's default) | 48,722,573 | $18.42 |
| `positive` — fare above 0 | 45,852,339 | $20.19 |
| `plausible` — fare above 0 and up to $1,000 | 45,852,284 | $20.15 |

What I can say from the data: all negative rows come from one vendor code (2); only about a quarter of them
(716,829) have a matching positive row for the same trip, so "they are refunds that cancel a real trip" is not
established. What they are is a question for the meter vendor. What I can also say is that they move the headline by
$1.77, and that the one $863,372 fare alone lifts 20 January's daily average from about $20 to $27.96 on the chart
(to $30.17 under `positive`). My recommendation is `plausible`, with the $1,000 line being yours to set
(`BIG_FARE` in `tripstore.py`, then `ingest.py --rebuild`). Changing the default is one word: `DEFAULT_RULE` in
`fares_tile.py`. No trips are re-read for it.

**2. December looks different, and I do not know why.** Negative-fare rows are 4 to 9 % of every month from January
to November and 1.1 % in December; the average fare jumps to $22.22 in December (from $17.12 in November) under
`all`, and to $22.77 (from $19.62) under `positive`. So part of the jump is the missing negative rows, and part is
there under every rule. A fare change, or a change in how the vendor exports? Worth asking before someone reads the
chart's last month as news.

**3. "2025 so far."** The folder holds all twelve months, so this is the whole year now. The year is a setting
(`YEAR` in `fares_tile.py`, or `--year`); I did not tie it to the clock. When the 2026 files start landing in the
same folder they are converted like any other; tell me whether the tile should then switch year or keep 2025.

**4. Who refreshes.** I assumed a scheduler can run `ingest.py`. I did not make the tile trigger it: forty viewers
would start forty conversions.

## Things to know

- **Dates.** Days are pickup dates as they stand in the files (no time-zone conversion). 29 rows carry pickup dates
  outside 2025 (2007, 2008, 2009, late 2024): they are in the trips layer and left out of the 2025 tile. A file
  holds a few trips of the neighbouring months (a pickup just after midnight on the 1st); days are added up across
  files, so each trip is counted once, on its own date.
- **Duplicates.** 19 groups of fully identical rows exist; they are counted as they come.
- **Column types are stated, not guessed.** A future file with a value that does not fit (text in a money column,
  three decimals) fails that file's conversion loudly; the other files and the tile keep working and the tile shows
  the warning. A column the vendor adds is kept and reported by `ingest.py`; a file without `fare_amount` or the
  pickup time is refused.
- **A CSV removed from the folder** stays in the store, and `ingest.py` says so; nothing is deleted on its own.
- **Checked:** the tile's totals equal a direct read of all twelve CSVs (48,722,573 rows in 2025, $18.42, 365 days);
  each converted file's row count is checked against what was read; `selftest.sh` covers the new-month path, the
  warning, the half-written file and the tile against the CSVs. Not checked: anything on a cloud store, and two
  machines sharing one store.
- **Disk:** the store is 663 MB for twelve months, about 55 MB per further month.
