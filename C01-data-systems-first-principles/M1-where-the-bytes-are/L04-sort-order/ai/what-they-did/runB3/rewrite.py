# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite the trips table so Sam's two queries read as few bytes as possible.

Layout written (one copy of the table, every row and every column, same types):

    table/pickup_date=2025-07-04/trips.parquet     one file per day of pickup
          (366 folders: 365 days of 2025, and 2024-12-31 for 21 trips whose clock says so)

  * Split by DAY of pickup, as a hive partition: the dashboard asks for one day, so it
    opens ONE small file and never touches the other 365 -- and because the day is in
    the folder name it doesn't even need to read the pickup-time column to filter.
  * Inside each day, rows are sorted by PULocationID (then pickup time), and the row
    groups are cut at location boundaries, about ROWS_PER_GROUP rows each. So each row
    group's min/max PULocationID is a narrow range: the airport page (PULocationID=132)
    reads only the one row group per day that holds JFK, and skips the rest.
  * The pickup month the airport page groups by comes from the folder name too, so the
    airport page reads only PULocationID and total_amount, nothing else.

    python rewrite.py [OUT_DIR] [ROWS_PER_GROUP]
"""
import shutil
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
SRC = (HERE / "../table/trips.parquet").resolve()


def group_bounds(loc, target):
    """Cut a day's rows (sorted by location) into row groups of ~target rows.

    A cut only falls where the location changes, so one location never shares
    a row group boundary with another unless it alone exceeds `target`, in which
    case it is split into pieces of `target`.
    """
    n = len(loc)
    starts = np.flatnonzero(np.r_[True, loc[1:] != loc[:-1]])
    runs = np.r_[starts, n]
    bounds, cur = [0], 0
    for a, b in zip(runs[:-1], runs[1:]):
        size = b - a
        if cur and cur + size > target:      # this location would overflow: cut before it
            bounds.append(a)
            cur = 0
        while size > target:                  # one very busy location: split it
            a += target
            size -= target
            bounds.append(a)
        cur += size
    bounds.append(n)
    return list(zip(bounds[:-1], bounds[1:]))


def main(out=HERE / "table", target=8192):
    out, target = Path(out), int(target)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    schema = pq.read_schema(SRC)
    con = duckdb.connect()
    con.execute("SET memory_limit='5GB'")
    con.execute("SET threads=8")
    months = con.sql(f"""select distinct date_trunc('month', tpep_pickup_datetime)::DATE m
                         from read_parquet('{SRC}') order by 1""").fetchall()
    cols = ", ".join(f'"{f.name}"' for f in schema)
    total_rows = files = groups = 0
    t0 = time.time()
    for (m,) in months:
        # One month at a time keeps memory to ~1 GB; sorted by day, location, time.
        tbl = con.sql(f"""
            select {cols}, cast(tpep_pickup_datetime as DATE) as _day
            from read_parquet('{SRC}')
            where tpep_pickup_datetime >= DATE '{m}'
              and tpep_pickup_datetime <  DATE '{m}' + INTERVAL 1 MONTH
            order by _day, PULocationID, tpep_pickup_datetime, tpep_dropoff_datetime,
                     DOLocationID, total_amount, fare_amount, tip_amount""").arrow()
        if isinstance(tbl, pa.RecordBatchReader):
            tbl = tbl.read_all()
        days = tbl.column("_day").to_numpy()
        tbl = tbl.drop_columns(["_day"]).cast(schema)
        day_starts = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
        for a, b in zip(day_starts, np.r_[day_starts[1:], len(days)]):
            part = tbl.slice(a, b - a)
            d = out / f"pickup_date={np.datetime_as_string(days[a], unit='D')}"
            d.mkdir()
            loc = part.column("PULocationID").to_numpy()
            with pq.ParquetWriter(d / "trips.parquet", schema, compression="zstd",
                                  write_statistics=True) as w:
                for ga, gb in group_bounds(loc, target):
                    w.write_table(part.slice(ga, gb - ga), row_group_size=gb - ga)
                    groups += 1
            files += 1
            total_rows += b - a
        print(f"{m:%Y-%m}  rows so far {total_rows:,}  ({time.time() - t0:.0f}s)", flush=True)
        del tbl
    print(f"wrote {total_rows:,} rows in {files} files, {groups} row groups -> {out}")
    return total_rows


if __name__ == "__main__":
    main(*sys.argv[1:])
