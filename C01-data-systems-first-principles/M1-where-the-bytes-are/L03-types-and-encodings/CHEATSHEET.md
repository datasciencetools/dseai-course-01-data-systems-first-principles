# DSEAI · Course 1 · Lesson 3 — Types and encodings — cheat sheet

**Two layers, two jobs.** TYPE → how a filter may be written and still skip. ENCODING (+ compression) → what is stored.

**State the schema; never let a reader guess.** pandas parses no dates unless told: a time becomes TEXT.
```python
pd.read_csv(path, parse_dates=["tpep_pickup_datetime", "tpep_dropoff_datetime"], dtype={...})
# or DuckDB: read_csv(path, columns={'tpep_pickup_datetime': 'TIMESTAMP', ...})
```
A test that fails if the time is ever text again:
```python
assert pa.types.is_timestamp(pq.ParquetFile(f).schema_arrow.field("tpep_pickup_datetime").type)
```

**A cast on text skips nothing:** `WHERE CAST(t AS DATE) = DATE '2025-03-14'` on a text column reads every row group.
On a timestamp it skips (DuckDB 2.0.1 turns that cast into a range; another engine may not). (A text RANGE
`t >= '2025-03-14' AND t < '2025-03-15'` skips too — only because this text sorts like time.)

**Encodings** (pyarrow writes a dictionary by default, and gives up on it once it holds
1,048,576 bytes of values in a row group: the rest of that row group is written plain):
| encoding | needs | the payment type of 2025 (48,722,602 rows, 6 values) |
| --- | --- | --- |
| plain | — | 390.0 MB |
| dictionary | repeats | 9.5 MB (× 41) |
| runs (RLE) | order | 193 KB (× 2,018 overall) |
| delta | pays most with order (times, ids) | March's pickups, sorted: 33.2 MB → 11.3 MB |

A dictionary on values that are mostly distinct: March's pickup times as text are
44.1 % distinct; kept whole, a dictionary saves
34.4 % before compression and nothing after it (Snappy:
22.3 MB against 22.0 MB plain);
pyarrow's default saved 3.5 % before compression. Deltas under ZSTD (pyarrow's default level):
60.0 % saved sorted, −2.2 %
in the file's order (a negative share: there the deltas cost bytes), 16.0 %
in a random order.
```python
pq.write_table(t, path, use_dictionary=False)                     # plain
pq.write_table(t, path, column_encoding={"c": "DELTA_BINARY_PACKED"}, use_dictionary=False)
pq.write_table(t, path, compression="zstd", compression_level=3)
```

**Narrowing an integer** (int64 → int8) after a dictionary: 8.21 MB →
8.17 MB on the payment type (about half a percent). Parquet has no 1-byte integer: written
plain, an int8 takes 4.0 bytes a value. Choose a type for MEANING (a
cent stays a cent, a code stays a code), and measure before counting it as a saving.

**The ladder:** one change → one rebuild → one number (store size, the day's bytes, each column's size from the
footers). Keep a change only if its own number says so. A sort can make one column smaller and another bigger: here
the sort by pickup time spread each month's blank rows (no passenger count, payment type 0) through every row group.
The payment type lost most of its long runs (rows in runs of 8 or more:
67.5 % →
14.5 %) and grew 5.1 MB →
11.1 MB; the fare had almost no runs to lose, but the median row group's distinct fares went from
2,780 to 8,460, so a row's
dictionary number takes more bits (11.8 →
13.3 a row in the data pages), and it grew 59.0 MB → 67.2 MB.
Sorted by pickup time with each month's blank rows kept together, the growth is gone: the fare
59.0 MB, the payment type 5.1 MB.

**No value may change:** compare EVERY column after every change (an order-free fingerprint: `sum(hash(...))` per
column), and say how you compared. `float32` for money changes values.

Video: VIDEO: (added at upload) · Lesson page: https://github.com/datasciencetools/dseai-course-01-data-systems-first-principles/tree/main/C01-data-systems-first-principles/M1-where-the-bytes-are/L03-types-and-encodings
