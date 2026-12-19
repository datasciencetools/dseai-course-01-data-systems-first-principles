# DSEAI · Course 1 · Lesson 1 — The query that reads everything — cheat sheet

**The idea.** A query's first cost is the bytes it must READ. The layout decides them before the SQL is written.

**Measure bytes, not only seconds.** On Linux: count what `read`/`pread64` returned on the data files
(`strace -f -y -e trace=read,pread64`; the course's `lab/bytes.py`). `/proc/self/io` counts the libraries too.

**Row (CSV) vs columnar (Parquet).**
| | row layout | columnar layout |
| --- | --- | --- |
| one column, every row | reads the whole file | reads that column's chunks |
| knows a column's size before reading | no | yes: the footer |
| add one record | append a line | rewrite (or add a file) |

**The floor of a question over every row** = the chunks of the columns the QUESTION needs + the footers.
```python
import pyarrow.parquet as pq
meta = pq.ParquetFile(path).metadata
meta.row_group(g).column(c).total_compressed_size   # one chunk
meta.row_group(g).column(c).path_in_schema          # its column
```
The footer's own length: the 4 bytes before the file's last 4 (`PAR1`).

**Above the floor (measured on DuckDB 2.0.1, these files).** One large column (fare, pickup time, tip):
1.2 % to 1.7 % above. A small column: the same
0.9 MB above it for every column measured (the year's footers read nearly twice over) dominates. Two columns far
apart, or a filter on a far column: often MUCH more — the engine may read what lies between, and how much moves from
run to run and with the thread count. Measure; do not derive.

**The query an agent writes.** Watch for: a `UNION ALL` of SELECTs that each read the same columns (their bytes twice) · a filter on a column the
question never asked for · a comment ("reads only the columns it needs") that is true of the SQL and not of the bytes.

**A byte budget (a test).** Floor from the question → measure an honest one-pass query several times → budget above
the most it read, with room, written beside the floor → the test fails above it.

**In the ticket (the two sentences).** How reading is billed ("we pay for every byte a query reads"), and what else
will be asked ("analysts will ask other questions").

Video: VIDEO: (added at upload) · Lesson page: https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles/tree/main/C01-data-systems-first-principles/M1-where-the-bytes-are/L01-the-query-that-reads-everything
