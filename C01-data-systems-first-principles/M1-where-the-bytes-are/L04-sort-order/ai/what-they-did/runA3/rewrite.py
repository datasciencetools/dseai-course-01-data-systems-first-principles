# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite the 2025 taxi trips table so the dashboard and airport queries read less.

The new table has the same 20 columns, the same types and the same 48,722,594 rows. Only the ORDER of
the rows and where the row groups are cut change:

  * rows sorted by (pickup WEEK, PULocationID, tpep_pickup_datetime)
  * a row group never spans two weeks (or two months); each week-in-a-month is cut into equal row
    groups of at most ROWS_PER_GROUP rows (131,072 -> 405 row groups, about as many as the original 397)

Why: Parquet keeps a min and max of every column in every row group, and pandas/pyarrow (with
`filters=`) and DuckDB skip a row group whose min/max cannot match.
  * inside each week the rows are grouped by pickup zone, so JFK's ~40k trips a week sit in one or
    two of the week's ~7 groups -> the airport query skips ~80% of the file (it read all of it before);
  * a day's trips lie inside its week's groups, so the one-day query reads a week's worth of row
    groups at most (in practice ~6 MB, against ~3 MB on the original -- the same time, within noise).

Measured alternatives (see REPLY.md): sorting by DAY first with small row groups reads the fewest
bytes for both queries but is SLOWER in pandas (3,157 row groups: a 7.7 MB footer to parse on every
read); sorting by MONTH first helps JFK most but makes the dashboard read 12x more.

Usage:  python rewrite.py [SOURCE] [DEST]
"""
import os
import sys
import time

import duckdb
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else (
    "/work/trial/table/trips.parquet")
DEST = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "table", "trips.parquet")
LEAD = os.environ.get("LEAD", "week")          # the time bucket rows are grouped by first
assert LEAD in ("day", "week", "month")
ROWS_PER_GROUP = int(os.environ.get("ROWS_PER_GROUP", 131072))

os.makedirs(os.path.dirname(DEST), exist_ok=True)
tmp_dest = DEST + ".part"

con = duckdb.connect()
con.execute("SET memory_limit='5GB'")
con.execute(f"SET temp_directory='{os.path.join(HERE, 'tmp')}'")
con.execute("SET enable_progress_bar=false")

schema = pq.read_schema(SRC)
n_src = pq.ParquetFile(SRC).metadata.num_rows
n_null = con.sql(
    f"SELECT count(*) FROM read_parquet('{SRC}') WHERE tpep_pickup_datetime IS NULL").fetchall()[0][0]
assert n_null == 0, "rows without a pickup time: decide where they go before rewriting"
months = [r[0] for r in con.sql(
    f"SELECT DISTINCT date_trunc('month', tpep_pickup_datetime)::DATE m FROM read_parquet('{SRC}') ORDER BY m"
).fetchall()]

t0 = time.time()
written = groups = 0
with pq.ParquetWriter(tmp_dest, schema, compression="zstd", write_statistics=True) as w:
    for m in months:
        # one month at a time keeps memory at ~2.7 GB
        tbl = con.sql(f"""
            SELECT * FROM read_parquet('{SRC}')
            WHERE tpep_pickup_datetime >= DATE '{m}'
              AND tpep_pickup_datetime <  DATE '{m}' + INTERVAL 1 MONTH
            ORDER BY date_trunc('{LEAD}', tpep_pickup_datetime), PULocationID, tpep_pickup_datetime
        """).to_arrow_table().cast(schema)
        buckets = con.sql(f"""
            SELECT date_trunc('{LEAD}', tpep_pickup_datetime) b, count(*) n FROM tbl GROUP BY b ORDER BY b
        """).fetchall()
        off = 0
        for _, n in buckets:
            k = -(-n // ROWS_PER_GROUP)                          # row groups for this bucket
            bounds = [off + (n * i) // k for i in range(k + 1)]  # equal-sized cuts
            for a, b in zip(bounds, bounds[1:]):
                w.write_table(tbl.slice(a, b - a), row_group_size=b - a)
                groups += 1
            off += n
        assert off == tbl.num_rows
        written += tbl.num_rows
        print(f"{m:%Y-%m}: {tbl.num_rows:>9,} rows  ({time.time() - t0:3.0f} s)", flush=True)

assert written == n_src, (written, n_src)
os.replace(tmp_dest, DEST)

# check: the same rows as the source (count and column sums)
cols = ["count(*)", "sum(epoch_us(tpep_pickup_datetime))", "sum(epoch_us(tpep_dropoff_datetime))",
        "sum(PULocationID)", "sum(DOLocationID)", "sum(payment_type)", "sum(tip_amount)",
        "sum(total_amount)", "sum(trip_distance)", "sum(VendorID)"]
q = "SELECT " + ", ".join(cols) + " FROM read_parquet('{}')"
a, b = con.sql(q.format(SRC)).fetchall()[0], con.sql(q.format(DEST)).fetchall()[0]
assert all(abs(x - y) <= 1e-9 * max(1, abs(x)) for x, y in zip(a, b)), (a, b)
assert pq.read_schema(DEST).equals(schema)
print(f"done: {written:,} rows, {groups} row groups, {os.path.getsize(DEST) / 1e6:.0f} MB "
      f"(source {os.path.getsize(SRC) / 1e6:.0f} MB), same rows and schema as the source -> {DEST}")
