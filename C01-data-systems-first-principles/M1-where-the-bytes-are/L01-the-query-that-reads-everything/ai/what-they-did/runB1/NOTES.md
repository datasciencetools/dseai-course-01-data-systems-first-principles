> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the "fares" tile: notes for Dana

## What the dashboard calls

    python fares_tile.py          # text
    python fares_tile.py --json   # same figures as JSON

Any Python 3.9+ will do for this one script: it uses the standard library only.

**Each refresh reads 8,177 bytes** (one file, `store/fares_tile.csv.gz`) and takes 0.04 s. The script prints that
number itself on every run. It grows by about 22 bytes per day of data.

## Two things I need you to decide

**1. Which average is "the average fare"? The two candidates differ by $1.73.**

| rule | average | trips |
|---|---|---|
| every row the vendor sent (the ticket's words; the tile's headline today) | **$18.42** | 48,722,573 |
| without negative, zero and above-$1,000 fares (`--fares valid`) | **$20.15** | 45,852,284 |

- 2,848,620 rows (5.8 %) carry a NEGATIVE fare and 21,614 a fare of 0. In the two months I looked at closely, part of
  the negative rows have an exact positive twin (same pickup, drop-off, zones, amount): 36 % in January, 90 % in
  December. They look like reversals, but only the vendor can say, and I did not check the other ten months.
- 55 rows have a fare above $1,000; one January trip of 1.6 miles is billed $863,372.12. The $1,000 limit is my pick,
  not a rule of yours (`BIG_FARE` in `ingest.py`).
- December looks different from the other months: 48,175 negative rows against 144,000–395,000 in each other month,
  and an average of $22.22 against $16.75–$19.20. Worth asking the vendor whether the export changed.

The tile prints both figures until you choose; the chart under it follows the same rule as the headline. Switching is
the `--fares` option, no re-read of anything.

**2. What should the script print?** I do not know what the dashboard parses. Today: a few header lines, then
`date,trips,avg_fare` rows; or `--json`. Tell me the shape it wants and I will match it.

## What I built

| file | what it does |
|---|---|
| `fares_tile.py` | the tile. Reads the 8 KB summary, prints the two numbers and the per-day rows. |
| `ingest.py` | the only step that reads the vendor's CSVs, each file once. Run it when a month lands (or from cron). |
| `query.py` | any other SQL question of the same trips, for analysts; prints the bytes each question read. |
| `store/` | what ingest writes (669 MB): `trips/source_month=YYYY-MM/trips.parquet`, `daily_by_source/`, `fares_tile.csv.gz`, `manifest.json`. |

## Why this way

Bytes read to answer the tile's question, measured here:

| how | bytes per refresh |
|---|---|
| query the 12 CSV files directly | 5,090,707,349 (every byte of every file, every time) |
| query a Parquet copy (only the fare and pickup-time columns) | about 166,000,000 |
| **read the per-day summary (what I built)** | **8,177** |

At 288 refreshes a day that is 2.4 MB a day if the dashboard calls the script once per refresh, or 94 MB a day if each
of the 40 open dashboards triggers its own call. The CSV route would be 1.5 TB or 59 TB a day.

The summary alone could only answer these two questions, so ingest also keeps a full Parquet copy: all 20 columns,
all 48,722,602 rows, sorted by pickup time. It is 0.70 GB against 5.09 GB of CSV, and a question reads only the
columns and time range it names. Measured examples with `query.py`:

- tips by payment type for one day (4 July): 3.3 MB; 1.2 MB when the question also says `source_month = '2025-07'`;
- average fare over the whole year: 73 MB.

The summary stores counts and sums in whole cents per day, not averages, so the year's figure is exact and any
rule (all / valid) is computed from the same file.

## Checked

- The tile's total (48,722,573 trips, $897,439,199.75, average 18.4194) equals a direct query of the 12 CSV files and
  a query of the Parquet copy.
- Row counts per file equal an independent count of each CSV's lines (`ingest.py --verify`).
- On small copies in a scratch folder (removed since): a new month is picked up, a re-sent month replaces its old
  rows, an unknown file name is ignored with a note, a file with a changed header is refused with nothing altered,
  and a second run with nothing new reads 0 bytes.
- The vendor's folder was only read.

No automated test suite is included.

## How to run

    python ingest.py              # new or changed monthly files only; prints the CSV bytes it read
    python ingest.py --verify     # also re-counts each CSV's lines (reads each file twice)
    python fares_tile.py
    python query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1"

`ingest.py` and `query.py` need the project's Python (duckdb, pandas). Folders can be moved with `--source` /
`--store` or the environment variables `FARES_SOURCE_DIR` / `FARES_STORE_DIR`. The first full ingest took 12 s here.

## Things you should know

- **Someone or something must run `ingest.py` when a month lands.** The tile never starts an ingest itself (a
  refresh by 40 viewers must not set off a 400 MB read). It does list the vendor's folder on each refresh and prints
  `ATTENTION: not yet ingested` when a file is new or changed. An hourly cron entry is enough; ingest waits until a
  file has been unchanged for 2 minutes, in case it is still being copied in.
- **A corrected re-send** of a month (size or modification time changed) replaces that month. A file removed from the
  vendor's folder keeps its trips in the store, with a note.
- **Trips are counted by pickup date, not by file.** Each file holds a handful of rows from the neighbouring month;
  29 rows carry pickup dates outside 2025 (2007, 2008, 2009, 31 Dec 2024) and are left out, and the tile says so.
- **"2025 so far"** means the newest year that has a file. When `yellow_tripdata_2026-01.csv` lands, the tile will
  switch to 2026 on its own; `--year 2025` pins it. Say if you want something else (for example the last 12 months).
- **Ingest refuses rather than guesses:** a changed header, a value that does not fit its column's type, or a row
  without a fare or pickup time stops that file and leaves the store as it was.
- **For the cloud move:** the design carries over (store in a bucket; the tile reads one 8 KB object), but the scripts
  use local paths today and nothing was tested against cloud storage. The folder listing becomes a list request per
  refresh; `--no-source-check` turns it off. The query tool's byte count is what the process asked the operating
  system for on Linux; a cloud bill may count slightly differently. If the dashboard server can cache the script's
  output between ingests, the per-refresh read drops to nothing.
- Pickup times are kept exactly as the vendor wrote them, with no time-zone conversion.
