> DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The snippet is `snippet.py` in this folder. Paste it into your notebook and call `tips_by_payment("2025-07-04")`. It returns a pandas DataFrame and the number of bytes it read. Here is the output for 4 July 2025 (pickups from 00:00 up to, but not including, 00:00 on 5 July):

```
              trips  avg_tip
payment_type
0             34221     0.17
1             40780     4.34
2              9564     0.00
3               686     0.03
4              2934     0.00
total trips: 88,185   bytes read: 29,915,677 (29.9 MB)
```

I checked it against a full scan of all 12 files in DuckDB. The counts are identical and the averages agree to 1e-13.

## Bytes read for one day

- **4 July: 29.9 MB.** That is about 3.6% of the 831 MB folder. It took under a second and about 200 MB of memory.
- **For every day of 2025** (I ran all 365 and the results are in `bytes_per_day.csv`):
  - smallest: 11.9 MB
  - median: 29.9 MB
  - largest: 44.5 MB
  - days early in the year cost the most, at about 38 MB.
- For comparison, the usual one-liners on 4 July read more:
  - `pd.read_parquet(folder, columns=..., filters=...)`: 35.6 MB
  - DuckDB SQL over the folder: 36.1 MB
  - reading everything and filtering in pandas: the whole 831 MB.

## How the snippet keeps that low

1. It reads only the footer of each file (about 64 KB each, 0.8 MB for all 12). The footer has min and max pickup times for every block of about 1M rows (a "row group").
2. It reads the pickup column only for row groups whose min/max range could contain the day.
3. It reads `payment_type` and `tip_amount` only for row groups where the day actually turned up.

It never reads the other 17 columns.

## Why it checks all 12 files, not only July's

For a mid-month day like 4 July, all its trips are in the July file. But a month's first and last days always have a few trips in the neighbouring month's file. For example, 31 January has 30 trips in the February file. A snippet that picks the file from the date would quietly undercount those days. Checking all 12 footers costs only 0.8 MB.

**Note for the year's edges:** trips from late on 31 Dec 2025 will sit in the January 2026 file, which isn't in this folder yet. 1 Jan 2025 may also be missing a few trips that are in the December 2024 file.

## Why it can't go lower on these files as they are

The files aren't sorted by pickup time, and they have no page index. So the smallest unit any reader can skip is a whole column of a whole row group, about 4.4 MB for the pickup column.

On top of that, 29 trips have nonsense dates such as 2007, 2008 or 2009. Each one stretches the min/max of the row group it sits in. As a result, row groups in the July, August and November files look as if they could contain almost any day of the year. For 4 July, the snippet reads the pickup column of 6 row groups to find the 2 that actually hold the day. Those 4 extra checks are about 18 MB of the 30.

## How to make it much smaller

Since you'll run hundreds of days, I'd do a one-time rewrite before the move. Keep just these 3 columns, sorted by pickup time, with one folder per pickup day.

I tried it here with `relayout.py`:
- The one-time pass reads 264 MB (the three columns of all 12 files).
- The new copy is 219 MB.
- Each day's folder is 0.35 to 0.77 MB.

After that, the daily query is:

```python
df = pd.read_parquet(f".../relayout/pickup_date={day}", columns=["payment_type", "tip_amount"])
```

That reads **0.4 MB for 4 July, about 75 times less than 30 MB**, and gives the same numbers. It pays for itself after about 10 days of queries.

The catch is that someone has to own the copy and rebuild it when the TLC re-publishes a month. That's worth deciding with whoever sets up the cloud bucket. If you'd rather not keep a copy, the snippet above is the cheapest option on the original files.

## Things to know before you use the numbers

- **Payment type 0** is 34,221 trips on 4 July, which is 39% of the day. These are exactly the rows of one row group, so they come from a separate batch in the file. Code 0 isn't one of the classic codes 1 to 6. TLC's newer data dictionary lists 0 as "Flex Fare trip", but please check the current dictionary before you report it.
- **Cash tips (type 2) are not recorded**, so their average of 0.00 means "unknown", not "no tip". The real tip figure is the credit-card one: 40,780 trips with an average tip of $4.34.
- Disputes (type 4) and no-charge trips (type 3) can carry negative tips, which pull their averages towards zero.
- The day runs from midnight to midnight on the timestamps as written. These are local New York times with no time zone attached.

## Bytes in the cloud

On cloud storage you would open the files through fsspec or pyarrow's S3 filesystem instead of `CountingFile`. The billed bytes should be close to these figures. Readers on those filesystems sometimes read a little ahead, so measure one day there when you move.

Files in this folder:
- `snippet.py`: the snippet
- `check.py`: the comparison with a full scan, plus all 365 days
- `bytes_per_day.csv`: bytes read for each day
- `compare.py`: the other approaches, measured with the OS's read counter
- `survey.py` and `day_locations.json`: which file and row group holds each day
- `relayout.py`: the one-time rewrite
