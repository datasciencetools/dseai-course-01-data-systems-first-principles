# DSEAI · Course 1 · Lesson 2 — Inside the file — cheat sheet

**A Parquet file** = row groups (slices of rows) × column chunks, then a FOOTER: every chunk's place, size and
statistics (min, max, nulls).

**Read the footer (nothing else is read):**
```python
import pyarrow.parquet as pq
meta = pq.ParquetFile(path).metadata
col = meta.schema.names.index("tpep_pickup_datetime")
for g in range(meta.num_row_groups):
    s = meta.row_group(g).column(col).statistics
    print(g + 1, meta.row_group(g).num_rows, s.min, s.max)
```

**Predicate pushdown.** Hand the filter to the reader:
```python
pd.read_parquet(folder, columns=[...], filters=[("tpep_pickup_datetime", ">=", a), ("tpep_pickup_datetime", "<", b)])
```
Filtering AFTER `read_parquet` reads every row group. A day is `[a, a + 1 day)`: `<`, never `<=`.

**Predict the groups a filter opens:** those whose `[min, max]` overlaps the filter's range
(`min < b and max >= a`). Outside → skipped, certainly. Across → read, maybe — even if it holds nothing.
pyarrow skips rows by the row group: a whole group, or none of it. (Each data page's header also carries a min and
max; DuckDB 2.0.1 opens the same groups and can skip a page inside them.)

**One stray widens a group.** A 2009 trip in July's file makes that group's range 2009 → July: every day between
falls inside. Find strays from the footers: a group whose range leaves the file's month.

**Fix it where the file is written.** At ingest: strays → a quarantine file (counted, reported, never deleted); a
footer-only check on every file that lands. If one-day questions ARE the workload: sort by the filter's column, in
smaller row groups — and measure what that costs. Here, as pyarrow writes them by default (zstd), the sorted layout's
files are +6.9 % against the same rows written in the city's order and
group size: the small groups cost
+10.2 %, sorting by pickup time saved space
(−7.3 % in the large groups). Change one thing at a time when you price a
layout. And a sort order serves some questions and abandons others: lesson 4.

**Numbers from the video (the year 2025):** 4 July opened 6 of 53 groups
(4 hold none of the day) · 35.5 MB with the filter pushed,
265.1 MB filtering after · 12.1 MB once 8 strays are
quarantined · 3.4 MB sorted in 122,880-row groups.

Video: VIDEO: (added at upload) · Lesson page: https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles/tree/main/C01-data-systems-first-principles/M1-where-the-bytes-are/L02-inside-the-file
