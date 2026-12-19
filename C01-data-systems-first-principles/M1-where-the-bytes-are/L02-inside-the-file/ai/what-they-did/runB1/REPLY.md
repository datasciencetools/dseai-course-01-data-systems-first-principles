> DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The snippet is in `snippet.py`. Change `DAY` and rerun it. It prints the table and the number of bytes it read.
For 4 July 2025:

```
                     trips  avg_tip
payment_type                       
0 flex fare/unknown  34221     0.17
1 credit card        40780     4.34
2 cash                9564     0.00
3 no charge            686     0.03
4 dispute             2934     0.00
88,185 trips picked up on 2025-07-04; bytes read: 29,915,677 (29.9 MB)
```

I checked these numbers against a full scan of all twelve files, and they match. It runs in about 1 s and peaks at
about 220 MB of memory.

**How many bytes, and why that few.** The folder is 830 MB, and `pd.read_parquet` on it reads all of it. Even with
`columns=[...]` it still reads about 264 MB. The snippet reads **29.9 MB** for 4 July:
- It reads each file's footer (about 64 KB × 12 files). The footer stores the min and max pickup time for each
  ~1-million-row block ("row group"). Any block that can't contain the day is skipped without reading it.
- It reads only the pickup column of the blocks that remain. It reads `payment_type` and `tip_amount` only for
  blocks that actually contain the day.

**For any day, not just this one.** I estimated every day of 2025 from the files' own metadata and measured a few
days directly. The range is about **11 to 44 MB a day (median about 29 MB)**. Measured: 1 Jan 38.7 MB, 15 Mar
33.5 MB, 31 Jul 25.0 MB, 31 Dec 13.1 MB. So each hundred days costs about 3 GB. The
cost is not lower because a few blocks hold one stray bad timestamp, such as a 2009 or 2007 pickup. That widens
their min/max so they look as if they could contain almost any day, and the files hold no finer index to rule them
out. With these files as they are, this is the floor for standard tools. DuckDB or pyarrow `filters=` prune the same
way, but they read all three columns of every candidate block, about 35 MB for 4 July.

**If you can store one derived copy, it's about 100× cheaper.** Read the three columns once (≈264 MB) and write one
small Parquet file per pickup day. I tested this (`build_compact.py`, 9 s): 365 files of 218 to 462 KB (median
369 KB, 133 MB total). After that, a day costs about **0.37 MB**:

```python
trips = pd.read_parquet(f"compact/day={DAY}")   # same table as above
```

For 300 days that's about 0.4 GB in total (including the one-time pass), against about 8 to 9 GB with the snippet. When
the data moves to cloud storage, I'd do this once there.

**Things to know about the numbers:**
- I search every file, not just July's. Trips filed late end up in the next month's file. For example, 15 trips
  from 31 July are in the August file. The snippet finds them, and the bytes figure includes that search.
- The 31 December figure will be incomplete until the January 2026 file is in the folder, because its late trips
  will land there. The snippet picks that file up automatically.
- Days use the files' local NYC clock: midnight to midnight, end of day excluded.
- Tips are only recorded for card payments, so cash shows 0.00 because cash tips aren't captured, not because cash
  riders don't tip. Type 0 (34k trips, all from one block of the July file) is the TLC's "flex fare / unknown" code
  and is almost all untipped. Disputes and refunds can carry negative tips. I've left them in the average.

Cheers
