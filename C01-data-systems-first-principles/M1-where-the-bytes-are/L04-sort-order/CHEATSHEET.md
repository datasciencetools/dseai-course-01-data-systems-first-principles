# DSEAI · Course 1 · Lesson 4 — Sort order is a decision — cheat sheet

**A sort narrows its first key's ranges — and those of any column that follows it closely, row by row** (the drop-off
time with the pickup time: one drop-off day opens 3 of 397 row
groups). A column that does not follow the key (the zone) keeps the full range in every row group, so its filter skips
nothing.

**Read it from the footer before you choose:**
```python
m = pq.ParquetFile(path).metadata; c = m.schema.names.index("PULocationID")
[(m.row_group(g).column(c).statistics.min, m.row_group(g).column(c).statistics.max) for g in range(m.num_row_groups)]
```
Groups a filter opens = those whose `[min, max]` overlaps it.

**The table of four (the video, the year 2025, 397 row groups):**
| sorted by | one day | the airport page (JFK) |
| --- | --- | --- |
| pickup time | 2 groups · 2.5 MB | 397 groups · 322.3 MB |
| zone, then time | 141 groups · 156.1 MB | 18 groups · 21.3 MB |

**Write the workload down, next to the table:** each query · its filter AS PEOPLE WRITE IT · runs a day.

**Price every candidate on the whole workload: runs × bytes.** Not runs alone (the rare page was
91.3 % of the bill), not bytes alone. Then name the LOSER, if there is
one — every query that reads more than today — with its factor.

**Compound keys:** a coarse first key (week, month) + a second (zone). The first key's GRAIN and where row groups are
CUT set the split: week → zone 10.76 GB a day; cut at each week's end (agent A3)
7.87 GB; month → zone no better than as delivered.

**A layout and its queries are one change:** ship them together, and re-run every query that reads the table as people
really write it (day folders + Sam's own dashboard: 366 files opened,
× 6.9 to × 7.0) — and the
agent's own query too (run A1's own dashboard: 1.4 MB; Sam's on the same table:
9.8 MB).

**A sort can grow the file:** in zone order each row group holds weeks of timestamps, nearly all distinct
(95.8 %; by time 44.7 %):
+31.1 %.

Video: VIDEO: (added at upload) · Lesson page: https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles/tree/main/C01-data-systems-first-principles/M1-where-the-bytes-are/L04-sort-order
