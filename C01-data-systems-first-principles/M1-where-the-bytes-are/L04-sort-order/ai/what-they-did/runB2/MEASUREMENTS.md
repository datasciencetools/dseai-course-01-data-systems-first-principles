> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# How the layout was chosen — measurements

**How bytes are counted.** `countingfs.py` is a local filesystem handed to `pd.read_parquet(..., filesystem=...)`. It
counts every byte the reader actually pulls from the files: footers, column chunks, and the reader's own 64 KiB tail
read of each file it opens. I cross-checked it against the size of the column chunks the old table's airport query
must read: 371,740,739 bytes of chunks plus a 965,902-byte footer, against 372,772,177 bytes counted.

**What is compared.** On the old table each query is asked the best way it can be: only the columns it needs, and
the filter pushed down to row-group statistics. "Any day" is the dashboard run for each of the 365 days of 2025.
"A day of use" is 500 × the mean dashboard plus 50 × the airport page.

## Round 1: month folders (`experiments.log`)

Rows are sorted by day, then by pickup location. Statistics are on the two filter columns only, ZSTD 9, unless the
row says otherwise.

| layout | dashboard, 4 Jul | dashboard, mean day | airport page | a day of use |
|---|---:|---:|---:|---:|
| **old table** | 3,536,515 | 4,239,717 | 372,772,177 | 20.76 GB |
| one row group per day (time only) | 532,420 | 727,304 | 269,445,024 | 13.84 GB |
| day, then location bands of 32k rows | 842,631 | 1,132,275 | 82,495,555 | 4.69 GB |
| … 16k | 1,074,248 | 1,391,919 | 47,239,643 | 3.06 GB |
| … 8k | 1,600,257 | 1,932,365 | 32,246,610 | 2.58 GB |
| … 4k | 2,594,113 | 3,046,868 | 38,456,129 | 3.45 GB |
| 16k, statistics on all 20 columns | 1,284,899 | 1,614,173 | 49,894,275 | 3.30 GB |
| 16k, ZSTD 3 | 1,082,137 | 1,404,784 | 48,153,280 | 3.11 GB |
| 16k, ZSTD 19 | 1,068,799 | 1,384,326 | 46,592,286 | 3.02 GB |

With month folders, the dashboard was mostly paying for two things: the month file's footer (about 1 MB) and
`tpep_pickup_datetime` (about 0.65 MB a day), which it read only to apply its filter.

## Round 2: day folders (`experiments-day.log`) — the dashboard filters on the folder name

| layout | dashboard, 4 Jul | dashboard, mean day | airport page | a day of use |
|---|---:|---:|---:|---:|
| one row group per day | 167,333 | 241,221 | 115,158,886 | 5.88 GB |
| location bands of 32k rows | 172,320 | 250,301 | 49,141,154 | 2.58 GB |
| 16k | 174,259 | 254,020 | 37,901,322 | 2.02 GB |
| 12k | 177,233 | 259,426 | 33,960,681 | 1.83 GB |
| **8k (chosen)** | **186,871** | **272,938** | **30,679,095** | **1.67 GB** |
| 6k | 183,916 | 310,057 | 29,230,467 | 1.62 GB |
| 4k | 261,064 | 458,891 | 42,151,224 | 2.34 GB |
| 16k, a location with ≥ 4,096 rows in a day gets its own group | 181,705 | 280,918 | 29,545,855 | 1.62 GB |
| 16k / 32k / 8k, a location with ≥ 2,048 rows gets its own group | ≈245,000 | ≈491,000 | ≈47,800,000 | ≈2.63 GB |
| 8k, statistics on PULocationID only | 186,781 | 272,848 | 30,679,005 | 1.67 GB |

I chose 8k: it is within 3% of the best variant measured. The two that did slightly better (6k, and 16k with big
locations in their own groups) are tuned more tightly to this year's data.

## What the chosen table's airport page reads (`verify.py`)

Of 30,679,095 bytes:
- 23.9 MB is the reader's 64 KiB tail read of each of the 365 day files it opens. That holds the file's footer
  (about 34 KB) and the data just before it.
- About 6.8 MB is `PULocationID` and `total_amount` for the 366 row groups whose location range holds 132.

The dashboard opens one file in 27 reads. The airport page makes 1,096 reads, against 1,193 on the old table.

## Checks

- **Same rows.** `rewrite.py` checks the new table against the source: the same 48,722,594 rows, the same 20 column
  names and types, and an equal fingerprint of every whole row.
- **Same answers.** `verify.py` runs the dashboard on the new table and on the old one for all 366 days: all agree.
  Both queries also agree with DuckDB computing them straight from the old file.
- **Other airports.** The airport page also works for other locations: LaGuardia (138) reads 30,978,906 bytes on the
  new table, against 372,772,177 on the old.
- **The wrong filter.** If the dashboard filters on `tpep_pickup_datetime` instead of `pickup_date`, the answer is
  still right, but it reads 24,502,181 bytes because it opens every day's file.
