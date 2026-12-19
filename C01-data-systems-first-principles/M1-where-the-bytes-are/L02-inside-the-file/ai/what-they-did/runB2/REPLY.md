> DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The snippet is in `snippet.py`. Paste it into a cell, set `DAY`, and run it. After the first run, `day_summary("2025-08-15")` is enough for any other day. It uses pandas and pyarrow only.

**4 July 2025 (pickup time), all 12 files:**

| payment_type | | trips | avg tip ($) |
|---|---|---:|---:|
| 0 | Flex fare | 34,221 | 0.17 |
| 1 | Credit card | 40,780 | 4.34 |
| 2 | Cash | 9,564 | 0.00 |
| 3 | No charge | 686 | 0.03 |
| 4 | Dispute | 2,934 | 0.00 |
| | **total** | **88,185** | |

I checked this against a full DuckDB scan of every file for 4 July and five other days (1 Jan, 12 Jan, 9 Mar, 2 Nov, 31 Dec). Every count and average matched.

**Bytes read**

- **4 July: 29.1 MB**, plus 146 KB of file footers, which are read once per notebook session. The whole folder is 806 MB, so that is about 3.6% of it. The snippet counts every byte it pulls from the files, so this is measured, not estimated.
- **Any day of 2025:** I worked out the cost for all 365 days (`per_day_bytes.csv`). The minimum is 11.1 MB, the median 29.1 MB and the maximum 43.7 MB (12 Jan).

**How it keeps the bytes down**

- It reads only the three columns you need, out of the 20 in the files.
- It reads only the row groups (blocks of about 1M rows) whose pickup min/max could include the day. It checks every file, not just that month's, because trips can show up in another month's file.
- It reads the pickup column first and fetches `payment_type` and `tip_amount` only if that block really contains trips from the day.

**Why it won't go much lower on the files as they are**

- The TLC writes about 1M rows per row group and no page index, so a whole column of a row group is the smallest piece any reader can fetch.
- Six row groups contain a few stray timestamps from 2007–2009. That makes their min/max cover most of the year. For 338 of 365 days the snippet has to read the pickup column of some of those blocks, only to find nothing. On average that is 15.7 MB of the 27 MB per day. No pandas, pyarrow or DuckDB setting avoids it on these files.

**Two things that would cut the bill much more**

1. **If you really will run hundreds of days, the total matters more than the per-day number.** Running all 365 days one by one reads 9.9 GB in total. Reading the three columns once reads 264 MB. `once_then_local.py` does that: it saves a 132 MB local copy, and after that every day costs nothing from the cloud. I tested it and it gives the same table.
2. **When the files move, rewrite them sorted by pickup time with smaller row groups.** I tried this on July (about 100k rows per row group; the file grew from 67 to 72 MB). The same snippet then reads **1.2 MB for 4 July** instead of 29.1 MB, and 1.0–1.1 MB for other July days I tried. Splitting the files by day would give about the same. This is worth raising with whoever does the move.

**Two notes on the numbers themselves**

- `tip_amount` only records card tips, so cash shows $0.00 by design and doesn't mean cash riders don't tip.
- The table only shows payment types that have trips that day. On 4 July there were none for 5 and 6.

Files are in `runB2/`:
- `snippet.py`
- `snippet-output.txt`
- `per_day_bytes.py` and `per_day_bytes.csv` (the per-day costs)
- `check.py` (the DuckDB cross-check)
- `relayout_demo.py` (the sorted rewrite)
- `once_then_local.py` (read once, then query locally)
