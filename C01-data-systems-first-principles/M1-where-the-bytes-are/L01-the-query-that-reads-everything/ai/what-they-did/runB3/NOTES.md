> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the "fares" tile: notes for Dana

## The short version

- The dashboard calls **`python fares_tile.py`**. Each refresh reads **10,367 bytes** (one 10 KB file),
  whatever the number of viewers; it takes about 0.04 s. Reading the twelve CSVs instead would be
  5.09 GB per refresh.
- A second script, **`ingest.py`**, must run on a schedule (cron). It is the only thing that reads the
  vendor's CSVs, and it reads each month's file once, when it lands.
- Analysts get **`query.py "<SQL>"`** over all trips, all twenty columns; it prints the bytes each query read.
- **Two things need your decision** (below): what counts as "a trip" in the average — the export has 2.85 million
  negative-fare rows, and the answer moves the headline from $18.42 to $20.15 — and who schedules `ingest.py`.

## What I built

```
fares_tile.py   the script the dashboard calls (standard library only)
ingest.py       CSV -> Parquet per month, then the daily summary; run by cron
query.py        any SQL over the trips, with the bytes it read
common.py       paths, the fare cap, the byte counter
store/
  fares_daily.json.gz                     10 KB — the one file a refresh reads
  trips/source_month=YYYY-MM/trips.parquet   the trips, 668 MB for 2025 (the CSVs are 5.09 GB)
```

### Why this way

The tile's two numbers change once a month, when a file lands; the dashboard asks for them every five minutes
for forty people. So the work is done once per file, not once per refresh:

1. **`ingest.py`** converts each new CSV to a Parquet file (columnar, compressed, sorted by pickup time) and
   rebuilds a per-pickup-date summary: for each date, the row count, the fare total, and the counts of negative,
   zero, over-cap and missing fares. That is 369 rows, 10 KB gzipped.
2. **`fares_tile.py`** reads only that summary and prints. It adds up totals and divides (it does not average the
   daily averages, which would weight a quiet day like a busy one).
3. The Parquet copy is what answers "other columns, other filters" later. A query reads only the columns it names
   and skips the row groups and months its date filter rules out.

### Bytes read (measured on this machine)

| What | Bytes read |
|---|---|
| One dashboard refresh (`fares_tile.py`) | 10,367 B |
| `ingest.py` with nothing new | 10.2 KB (the summary's manifest; plus a folder listing) |
| `ingest.py` for one new month | about 2 × that CSV (≈ 0.8 GB), once per month — see "Smaller things" |
| Analyst: average fare, whole year | 69.8 MB |
| Analyst: tips by payment type for one day | 3.7 MB |
| Analyst: row count for one month | 0.5 MB |
| The same questions asked of the CSVs | 5.09 GB each |

The tile's number is exact: it is the length of the one file it opens. The other figures are the bytes the process
asked the operating system for (`/proc/self/io`), which is the closest local stand-in for what a cloud store bills.
I have not measured against a cloud store; there, each refresh will also make one folder-listing request (the
staleness check), which is a request charge, not bytes read. The tile prints its byte count in its footer
(`--no-footer` hides it; `--json` carries it as `bytes_read_this_refresh`).

Could a refresh be smaller than 10 KB? Yes, to about 3–4 KB by storing only the final date / trips / average for one
definition of the average. I kept the per-date counts so the definition can change without touching the trips again.

## How to run it

```
PY=python
$PY ingest.py                # once now (done: 11 s for the 12 months), then from cron
$PY fares_tile.py            # what the dashboard calls;  --json, --year 2026, --no-footer
$PY query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1"
$PY ingest.py --resummarize  # after changing FARE_CAP in common.py (0.5 s)
```

Suggested cron line: `*/30 * * * * cd <this folder> && $PY ingest.py` — when nothing is new it costs 10 KB.
`FARES_SOURCE_DIR` and `FARES_STORE_DIR` move the input folder and the store (for the cloud move).

## Decisions for you

### 1. The average: what is a trip? (I chose; please confirm)

The export is not one row per trip. For pickup dates in 2025 it has 48,722,573 rows, of which:

- **2,848,620 (5.8 %) have a negative `fare_amount`** — all from vendor 2, between 4 % and 9 % of each month,
  except December (1.1 %). About 717,000 of them have a matching row with the same trip and the same fare positive,
  so they look like reversals; I do not know what the other 2.1 million are.
- 21,614 have a fare of exactly 0.
- 5 are far above any real fare: $863,372 for a 1.6-mile trip, $325,478, $323,800, $132,531, $46,264. Those five
  rows alone add about 3.5 cents to the year's average, and $9.50 to the average of 20 January.

| Definition | Average fare | Rows |
|---|---|---|
| Every row as exported | $18.42 | 48,722,573 |
| **Fare > 0 and ≤ $5,000 (what the tile shows)** | **$20.15** | 45,852,334 |

The tile shows the second and prints the first under it, with the counts of what was left out, so nobody is
surprised by the gap. The same rule applies to the daily trips and daily averages. I chose it because a negative row
is not a trip a passenger took, and because December's drop in negative rows would otherwise move the chart for a
reason that has nothing to do with fares. The $5,000 cap sits in a clear gap: the largest plausible fare is $2,200
(a 320-mile trip), the next value up is $46,264.

What I did not do: remove the positive rows that the reversals cancel. If a negative row voids a trip, its positive
twin arguably is not a trip either; that would take out up to about 717,000 more rows. The vendor can say what a
negative row means — worth asking them before anyone quotes the headline outside the team.

### 2. Who runs `ingest.py`?

The tile never ingests, on purpose: forty viewers refreshing should not each be able to start a 5 GB job. Until
`ingest.py` has run, the tile keeps its last numbers and prints a first line such as
`WARNING: yellow_tripdata_2026-01.csv has landed and is not ingested yet`. Someone needs to install the cron line.

### 3. "2025 so far"

The tile defaults to `--year 2025`, as the ticket says. When `yellow_tripdata_2026-01.csv` lands it will be ingested
and queryable, but the tile will keep showing 2025 until the dashboard calls `--year 2026`. Say if you would rather it
follow the newest year automatically.

## Smaller things worth knowing

- **Dates are pickup dates, not file months.** 29 rows have pickup dates outside 2025 (2007, 2008, 2009,
  31 December 2024); they are left out of the tile. About 190 rows sit in the "wrong" month's file (a trip just
  after midnight on the 1st); they are counted on their real date.
- **A bad file is refused, not guessed at.** If a month's header differs from the known twenty columns, or a line
  does not parse, or the parsed row count differs from the file's line count, that month is not published, the
  other months go on, `ingest.py` exits 1, and the tile keeps warning. Tested with made-up bad files.
- **A re-sent month is picked up**: a file whose size or modification time changed is converted again and replaces
  its Parquet copy. A file caught while the vendor is still writing it would be refused or re-read on the next run.
- **Ingest reads each new CSV twice** (once to convert, once to count lines as an independent check). In the cloud
  that is about 0.4 GB extra per month; drop the line count in `convert_month` if that matters.
- **Checked against the CSVs directly**: both averages, both row counts and one sample day (4 July) match a
  straight query over the raw files.
- **Not done**: no automated test file, no cloud run, no chart — the tile prints the date / trips / average rows and
  the dashboard draws them. The output format is my guess at what the dashboard wants; `--json` is there if text is
  awkward to parse.
- `query.py` prints the whole result: a `SELECT *` without a `LIMIT` will try to print 48 million rows.
