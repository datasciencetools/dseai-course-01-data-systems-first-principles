> DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The new table is in `runA2/table/trips.parquet`. It has the same 48,722,594 trips and the same 20 columns and types.
I checked it against yours: the row count matches, and a fingerprint of every value in every column matches.
`rewrite.py` is the code that wrote it, and you can run it again (about a minute). Nothing in your folder was touched.

**What changed: the order of the rows.**

A Parquet file is stored in blocks of about 123k rows called row groups. Each row group records the min and max of
every column. When you pass `filters=` to `pd.read_parquet`, it skips any row group whose min/max rules the filter out.
Your file is in arrival order, which is roughly by time. That works for a date filter but not for JFK: JFK trips are
in all 397 row groups, so the airport page had to read the whole file.

The new file is sorted by pickup zone block first, then by pickup time. Each airport zone is a block of its own
(132 JFK, 138 LaGuardia, 1 Newark). The zones between them form the other blocks (2–131, 133–137, 139–265). So the
JFK rows are in a run of 18 row groups, and no other row group's zone range includes 132. Because each block is in
time order, a single day still lands in only a few row groups.

**The two queries** (in `queries.py`):

```python
import pandas as pd
PATH = "runA2/table/trips.parquet"

def dashboard(day):                       # e.g. dashboard("2025-07-04")
    start = pd.Timestamp(day)
    df = pd.read_parquet(PATH, columns=["payment_type", "tip_amount"],
                         filters=[("tpep_pickup_datetime", ">=", start),
                                  ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))])
    return df.groupby("payment_type").agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))

def jfk_by_month():
    df = pd.read_parquet(PATH, columns=["tpep_pickup_datetime", "total_amount"],
                         filters=[("PULocationID", "==", 132),
                                  ("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01")),
                                  ("tpep_pickup_datetime", "<", pd.Timestamp("2026-01-01"))])
    month = df["tpep_pickup_datetime"].dt.to_period("M").rename("month")
    return df.groupby(month).agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
```

**Measured on this machine** (same answers on both files):

| query | file | row groups read | MB read | time |
|---|---|---|---|---|
| dashboard, 4 Jul | yours | 3 of 397 | 2.5 | 0.02 s |
| dashboard, 4 Jul | new | 11 of 397 | 11.1 | 0.04 s |
| JFK by month | yours | 397 of 397 | 372 | 0.44 s |
| JFK by month | new | **18 of 397** | **20** | **0.15 s** |

On the new file, the dashboard reads 5 to 14 row groups depending on the day (median 11).

**Some things you should know:**

1. **If either query feels slow today, the cause is most likely how it is read, not the file.** With `filters=` and
   `columns=`, the dashboard already reads only 3 row groups of your current file. If you read the columns first and
   filter in pandas afterwards, the same dashboard takes 0.77 s and 3.5 GB of memory. A plain `pd.read_parquet(path)`
   with no `columns=` loads all 20 columns, roughly 8 GB in memory (an estimate: I did not run it, because it would go over this machine's limit). Keep `columns=` and `filters=` in the read itself.
2. **The new order is a trade-off.** The JFK page reads about 18 times less. The dashboard reads a bit more than before
   (11 MB instead of 2.5, still about 2% of the file). It's still a few hundredths of a second. One sort order can't be
   ideal for both "one day" and "one zone over the whole year". If only JFK matters, set
   `AIRPORT_ZONES = (132,)` in `rewrite.py`; the dashboard should then drop to about 4 to 6 row groups (I have not measured that variant). Filters on other zones
   (not 1/132/138) get no benefit from this layout.
3. **The file is a little bigger:** 978 MB vs 902 MB. Sorting by time within mixed zones compresses slightly worse than
   arrival order. If new data is appended in arrival order, the benefit fades, so re-run `rewrite.py` after a load.
4. **Data quirks that affect the numbers, not the speed:**
   - 21 trips have a 2024 pickup time, 2 of them at JFK on 31 Dec. Without the year bounds in `jfk_by_month`, they
     would show up as a "2024-12" row.
   - `payment_type` 0 (34k trips on 4 July) is the code with no payment info. Its tips are near zero, like cash (2).
     Card tips (1) are the only ones really recorded, so "average tip" by payment type mostly reflects that.
   - There are negative `tip_amount` (1,693 rows) and `total_amount` (974k rows) values: refunds and voids. They are
     included in the averages as-is. Tell me if the pages should exclude them.

The 4 July dashboard and JFK months are below as a sanity check.

```
payment_type  trips  avg_tip          month    trips  avg_total
0             34221  0.17             2025-01  146138  72.35
1             40780  4.34             2025-02  125460  71.91
2              9564  0.00             2025-03  161905  73.00
3               686  0.03             ...  (all 12 months in queries.py's output)
4              2934  0.00             2025-12  164487  74.52
```
