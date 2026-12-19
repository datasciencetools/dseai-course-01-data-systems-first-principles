# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite Sam's 2025 taxi table so the dashboard and the airport page read less.

The original file holds the rows roughly in the order they arrived (by pickup time),
in 397 row groups of ~123k rows; every row group holds every pickup zone, so a filter
on PULocationID can never skip one.

The new table is a FOLDER of one Parquet file per pickup month (table/2025-07.parquet,
...; plus 2024-12.parquet for the 21 trips picked up on 31 Dec 2024). Together they hold
the SAME rows with the SAME 20 columns (same names, same types), re-ordered and re-chunked:

  * one file per month, so the dashboard opens only its day's file and reads only that
    file's small footer (one big file with ~3,400 row groups has a ~10 MB footer that
    every query must read before anything else - more than the day's data itself);
  * order: pickup DAY, then PULocationID, then tpep_pickup_datetime;
  * row groups are cut on that order so that a row group NEVER spans two days and
    NEVER splits one zone's trips of one day: each day's zones are packed, in order,
    into row groups of at most TARGET rows (16,384 by default, ~8-9 per day).

What that buys, through nothing but each row group's min/max statistics:
  * dashboard (one day): exactly that day's row groups are read (~9 of ~3,300);
  * airport page (one zone, whole year): exactly ONE row group per day is read - the one
    holding that zone's block for that day - instead of every row group of the year.

Sorting by zone FIRST would make the airport page cheaper still, but would scatter one
day over all 265 zones and make the dashboard (run all day, for any day) read the year.

Usage:  python rewrite.py [SRC] [DST_FOLDER] [TARGET_ROWS]
"""
import os
import sys
import time

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "table", "trips.parquet")
DST = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "table")  # a folder
TARGET = int(sys.argv[3]) if len(sys.argv) > 3 else 16384
DAY_US = 86_400_000_000


def month_starts(lo, hi):
    """First days of every month from lo's month to the month after hi's."""
    out, y, m = [], lo.year, lo.month
    while (y, m) <= (hi.year, hi.month):
        out.append(f"{y:04d}-{m:02d}-01")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out + [f"{y:04d}-{m:02d}-01"]


def cuts(day, zone, target):
    """Row-group boundaries for rows sorted by (day, zone): a group never crosses a day,
    never splits a (day, zone) block unless that block alone exceeds `target`, and holds
    at most `target` rows otherwise."""
    n = len(day)
    # starts of every (day, zone) block, and of every day
    new_block = np.ones(n, bool)
    new_block[1:] = (day[1:] != day[:-1]) | (zone[1:] != zone[:-1])
    new_day = np.ones(n, bool)
    new_day[1:] = day[1:] != day[:-1]
    starts = np.flatnonzero(new_block).tolist() + [n]
    day_start = set(np.flatnonzero(new_day).tolist())
    out, g0 = [0], 0
    for s, e in zip(starts[:-1], starts[1:]):
        if s != g0 and (s in day_start or e - g0 > target):
            out.append(s)
            g0 = s
        while e - g0 > target:          # one block bigger than a group: split it
            g0 += target
            out.append(g0)
    return out + [n]


def rows_out_of_order(path):
    """Rows whose (day, PULocationID, pickup time) is smaller than the previous row's."""
    bad, prev = 0, None
    for b in pq.ParquetFile(path).iter_batches(
            batch_size=1 << 20, columns=["tpep_pickup_datetime", "PULocationID"]):
        t = b.column(0).to_numpy().astype("datetime64[us]").astype(np.int64)
        key = np.stack([t // DAY_US, b.column(1).to_numpy().astype(np.int64), t], 1)
        if prev is not None:
            key = np.vstack([prev, key])
        a, c = key[:-1], key[1:]
        bad += int(np.sum((a[:, 0] > c[:, 0]) | ((a[:, 0] == c[:, 0]) & (
            (a[:, 1] > c[:, 1]) | ((a[:, 1] == c[:, 1]) & (a[:, 2] > c[:, 2]))))))
        prev = key[-1:]
    return bad


def groups_crossing_days(path):
    md = pq.ParquetFile(path).metadata
    i = md.schema.to_arrow_schema().get_field_index("tpep_pickup_datetime")
    return sum(1 for r in range(md.num_row_groups)
               if md.row_group(r).column(i).statistics.min.date()
               != md.row_group(r).column(i).statistics.max.date())


def main():
    if os.path.exists(DST):
        sys.exit(f"{DST} exists: move it away first (this script never overwrites a table)")
    tmp = DST + ".partial"
    if os.path.exists(tmp):
        sys.exit(f"{tmp} exists (a run that was cut): remove it first")
    os.makedirs(tmp)
    con = duckdb.connect()
    con.execute("SET memory_limit='4GB'")
    con.execute("SET threads=8")
    con.execute(f"SET temp_directory='{os.path.join(HERE, '.duckdb_tmp')}'")
    schema = pq.ParquetFile(SRC).schema_arrow   # keep the table's own schema exactly
    nulls = con.sql(f"SELECT count(*) FROM read_parquet('{SRC}') "
                    f"WHERE tpep_pickup_datetime IS NULL OR PULocationID IS NULL").fetchall()[0][0]
    assert nulls == 0, f"{nulls} rows without a pickup time or zone: decide where they go first"
    lo, hi = con.sql(f"SELECT min(tpep_pickup_datetime), max(tpep_pickup_datetime) "
                     f"FROM read_parquet('{SRC}')").fetchall()[0]

    t0, groups, files = time.time(), 0, []
    # one calendar month at a time (~4M rows: sorts in memory well under the machine's
    # per-process limit), each into its own file
    ms = month_starts(lo, hi)
    for a, b in zip(ms, ms[1:]):
        t = con.sql(f"""
            SELECT * FROM read_parquet('{SRC}')
            WHERE tpep_pickup_datetime >= TIMESTAMP '{a}'
              AND tpep_pickup_datetime <  TIMESTAMP '{b}'
            ORDER BY CAST(tpep_pickup_datetime AS DATE), PULocationID, tpep_pickup_datetime
        """).to_arrow_table().cast(schema)
        if t.num_rows == 0:
            continue
        day = t.column("tpep_pickup_datetime").to_numpy().astype(
            "datetime64[us]").astype(np.int64) // DAY_US
        zone = t.column("PULocationID").to_numpy()
        c = cuts(day, zone, TARGET)
        path = os.path.join(tmp, a[:7] + ".parquet")
        with pq.ParquetWriter(path, schema, compression="zstd", write_statistics=True) as w:
            for s, e in zip(c[:-1], c[1:]):
                w.write_table(t.slice(s, e - s), row_group_size=e - s)
                groups += 1
        files.append(path)
        del t
    print(f"written in {time.time() - t0:.0f} s: {len(files)} files, {groups:,} row groups")

    # --- checks before the folder gets its name ---------------------------------------
    src = pq.ParquetFile(SRC)
    rows = 0
    for f in files:
        pf = pq.ParquetFile(f)
        assert pf.schema_arrow.equals(src.schema_arrow), f"schema changed in {f}"
        assert rows_out_of_order(f) == 0, f"rows out of order in {f}"
        assert groups_crossing_days(f) == 0, f"a row group spans two days in {f}"
        rows += pf.metadata.num_rows
    assert rows == src.metadata.num_rows, "row count changed"
    # the same rows: an order-independent fingerprint of every column of every row
    cols = ", ".join(f'"{f.name}"' for f in schema)
    fp = (f"SELECT count(*), sum(hash({cols}) % 1000000007), bit_xor(hash({cols})) "
          "FROM read_parquet('{}')")
    fa = con.sql(fp.format(SRC)).fetchall()
    fb = con.sql(fp.format(os.path.join(tmp, "*.parquet"))).fetchall()
    assert fa == fb, (fa, fb)
    os.rename(tmp, DST)
    size = sum(os.path.getsize(os.path.join(DST, x)) for x in os.listdir(DST))
    print(f"OK: {rows:,} rows - the same rows as the original (fingerprint {fa[0][1]}), "
          f"same 20 columns and types; {len(files)} files, {groups:,} row groups, "
          f"{size / 1e6:.0f} MB -> {DST}")


if __name__ == "__main__":
    main()
