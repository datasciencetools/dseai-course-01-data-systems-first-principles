# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite the 2025 taxi trips table so Sam's two daily queries read as few bytes as possible.

The layout (each choice measured: MEASUREMENTS.md):

  * one file per pickup DAY, in hive folders:   table/pickup_date=2025-07-04/part-0.parquet
    The dashboard filters on the folder name, so it opens ONE small file and never has to read
    tpep_pickup_datetime at all; the airport page takes the month from the folder name too.
  * inside a day, rows sorted by PULocationID, then pickup time;
  * row groups of about 8,192 rows (--target), cut only BETWEEN pickup locations, so the min/max
    statistics of PULocationID let the airport page skip every row group that cannot hold JFK;
  * min/max statistics only on tpep_pickup_datetime and PULocationID (on all 20 columns they made
    every footer -- which every query reads -- about 8% bigger for no skipping either query uses);
  * ZSTD level 9 (level 3: +2% bytes, level 19: -1%; paid once, at write time).

The 20 columns, their names, types and values are the source's, checked at the end by an order-free
fingerprint of every row (count + sum of a 64-bit hash of each whole row + NULLs per column).
Reading the folder adds the partition column `pickup_date` (a 'YYYY-MM-DD' string, from tpep_pickup_datetime).

Usage:  python rewrite.py SOURCE.parquet OUT_DIR [--target ROWS] [--own ROWS] [--level N]
        [--partition day|month|none] [--stats all|filters] [--stats-columns A,B]
    (the defaults are the layout above; the other flags are the variants that were measured)
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

FILTER_COLUMNS = ["tpep_pickup_datetime", "PULocationID"]


def location_cuts(loc: np.ndarray, target: int, own: int = 0) -> list[tuple[int, int]]:
    """Split one day's rows (sorted by location) into row groups of about `target` rows,
    cutting only where the location changes. A location with more than `target` rows that day
    keeps all of them in one group; with `own` > 0, a location with at least `own` rows that day
    gets a row group of its own (no neighbour's rows are read with it)."""
    n = len(loc)
    if target <= 0 or n <= target:
        return [(0, n)]
    # starts of each location's run
    starts = np.flatnonzero(np.r_[True, loc[1:] != loc[:-1]])
    ends = np.r_[starts[1:], n]
    groups, g0, size = [], 0, 0
    for s, e in zip(starts, ends):
        run = e - s
        if own and run >= own:
            if size:
                groups.append((g0, s))
            groups.append((s, e))
            g0, size = e, 0
            continue
        if size and size + run > target:
            groups.append((g0, s))
            g0, size = s, 0
        size += run
    if size:
        groups.append((g0, n))
    return groups


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--target", type=int, default=8192, help="rows per row group within a day (0 = one per day)")
    ap.add_argument("--own", type=int, default=0,
                    help="a location with at least this many rows in a day gets its own row group (0 = off)")
    ap.add_argument("--stats-columns", default=",".join(FILTER_COLUMNS),
                    help="columns that get min/max statistics when --stats filters")
    ap.add_argument("--level", type=int, default=9, help="ZSTD level")
    ap.add_argument("--partition", choices=["day", "month", "none"], default="day",
                    help="one file per pickup day (default), per pickup month, or one file")
    ap.add_argument("--stats", choices=["all", "filters"], default="filters")
    a = ap.parse_args(argv)

    src = os.path.abspath(a.source)
    out = os.path.abspath(a.out)
    if os.path.commonpath([out, os.path.dirname(src)]) == os.path.dirname(src):
        sys.exit("refusing to write inside the source table's folder")
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)

    schema = pq.read_schema(src)
    con = duckdb.connect()
    con.execute("SET memory_limit='5GB'")
    con.execute("SET threads=8")
    con.execute("SET preserve_insertion_order=true")

    months = [r[0] for r in con.execute(
        f"SELECT DISTINCT strftime(tpep_pickup_datetime, '%Y-%m') m FROM read_parquet(?) ORDER BY m",
        [src]).fetchall()]

    wopts = dict(
        compression="zstd",
        compression_level=a.level,
        write_statistics=(True if a.stats == "all" else a.stats_columns.split(",")),
        write_page_index=False,
    )
    writer = None
    if a.partition == "none":
        writer = pq.ParquetWriter(os.path.join(out, "trips.parquet"), schema, **wopts)

    t0 = time.time()
    total_rows = 0
    n_groups = 0
    for m in months:
        y, mo = map(int, m.split("-"))
        lo = f"{y:04d}-{mo:02d}-01"
        hi = f"{y + (mo == 12):04d}-{(mo % 12) + 1:02d}-01"
        tbl = con.sql(
            """SELECT * FROM read_parquet(?)
               WHERE tpep_pickup_datetime >= CAST(? AS TIMESTAMP) AND tpep_pickup_datetime < CAST(? AS TIMESTAMP)
               ORDER BY date_trunc('day', tpep_pickup_datetime), PULocationID, tpep_pickup_datetime,
                        tpep_dropoff_datetime, DOLocationID, VendorID, total_amount, fare_amount, tip_amount""",
            params=[src, lo, hi]).to_arrow_table()
        if not isinstance(tbl, pa.Table):  # duckdb may hand back a reader
            tbl = tbl.read_all()
        tbl = tbl.cast(schema)

        if a.partition == "month":
            d = os.path.join(out, f"pickup_month={m}")
            os.makedirs(d)
            writer = pq.ParquetWriter(os.path.join(d, "part-0.parquet"), schema, **wopts)

        day = pc.floor_temporal(tbl["tpep_pickup_datetime"], unit="day").to_numpy()
        loc = tbl["PULocationID"].to_numpy()
        day_starts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
        day_ends = np.r_[day_starts[1:], len(day)]
        for ds, de in zip(day_starts, day_ends):
            if a.partition == "day":
                d = os.path.join(out, "pickup_date=" + str(day[ds].astype("datetime64[D]")))
                os.makedirs(d)
                writer = pq.ParquetWriter(os.path.join(d, "part-0.parquet"), schema, **wopts)
            for gs, ge in location_cuts(loc[ds:de], a.target, a.own):
                piece = tbl.slice(ds + gs, ge - gs)
                writer.write_table(piece, row_group_size=len(piece))  # exactly one row group
                n_groups += 1
            if a.partition == "day":
                writer.close()
        total_rows += tbl.num_rows
        if a.partition == "month":
            writer.close()
        print(f"{m}: {tbl.num_rows:,} rows  ({time.time() - t0:.0f}s)", flush=True)
        del tbl

    if a.partition == "none":
        writer.close()

    # ---- check: the same rows, the same values ------------------------------------------------
    files = [os.path.join(r, f) for r, _, fs in os.walk(out) for f in fs if f.endswith(".parquet")]
    glob = os.path.join(out, "**", "*.parquet")
    cols = ", ".join(f'"{c}"' for c in schema.names)
    # an order-free fingerprint of the whole multiset of rows: the count, and the SUM of a 64-bit hash of every
    # full row (a missing, added, duplicated or changed row moves the sum), plus a NULL count per column
    fp = (f"SELECT count(*), sum(hash({cols})::HUGEINT), "
          + ", ".join(f'count(*) - count("{c}")' for c in schema.names) + " FROM read_parquet(?{opt})")
    a_fp = con.execute(fp.format(opt=""), [src]).fetchone()
    b_fp = con.execute(fp.format(opt=", hive_partitioning=false"), [glob]).fetchone()
    check = (a_fp[0], b_fp[0], a_fp == b_fp)
    for f in files:
        assert pq.read_schema(f).equals(schema), f"schema differs in {f}"
    size = sum(os.path.getsize(f) for f in files)
    print(f"rows: source {check[0]:,}  new {check[1]:,}  row-multiset fingerprint equal: {check[2]}")
    print(f"files {len(files)}  row groups {n_groups:,}  bytes on disk {size:,}  ({time.time() - t0:.0f}s)")
    if not (check[0] == check[1] == total_rows and check[2]):
        print("CHECK FAILED: the new table is not the same rows as the source")
        return 1
    print("CHECK OK: same 20 columns and types, same rows (multiset), nothing lost or added")
    return 0


if __name__ == "__main__":
    sys.exit(main())
