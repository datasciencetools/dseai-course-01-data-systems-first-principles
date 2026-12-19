#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Ask any question of the trips, in SQL, and see what it read (OPS-412).

Two tables are there:

    trips        every row of every CSV export, all columns, plus `pickup_date`
    daily_fares  one row per pickup date (what the dashboard's tile reads)

    python query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1 ORDER BY 1"
    python query.py "SELECT avg(trip_distance) FROM trips WHERE pickup_date = DATE '2025-07-04'"
    python query.py --csv "SELECT * FROM daily_fares" > daily.csv

Only the columns a query names are read, and — for a filter on `pickup_date`
or `tpep_pickup_datetime` — only the parts of the files that hold those dates.
`SELECT *` reads everything: name the columns you need.
"""
from __future__ import annotations

import argparse
import sys
import time

import duckdb

import tripstore as ts


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    # union_by_name: a column the vendor adds in a later month reads as NULL
    # for the months before it instead of breaking the query.
    con.execute(f"""CREATE VIEW trips AS SELECT * FROM read_parquet(
        {ts.sql_str(ts.TRIPS_DIR / '*.parquet')}, union_by_name=true)""")
    con.execute(f"CREATE VIEW daily_fares AS SELECT * FROM read_parquet({ts.sql_str(ts.DAILY_FARES)})")
    return con


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sql")
    ap.add_argument("--csv", action="store_true", help="print the whole result as CSV")
    args = ap.parse_args()

    stored = sum(p.stat().st_size for p in ts.TRIPS_DIR.glob("*.parquet"))
    con = connect()
    b0, t0 = ts.process_bytes_read(), time.time()
    rel = con.sql(args.sql)
    if rel is None:
        return 0
    if args.csv:
        rel.write_csv("/dev/stdout", header=True)
    else:
        rel.show(max_rows=60, max_width=200)
    b1 = ts.process_bytes_read()
    if b0 is not None:
        read = b1 - b0
        print(f"bytes read: {read:,} of {stored:,} stored as trips "
              f"({100 * read / stored:.2f} %), {time.time() - t0:.2f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
