#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Ask any question of the trips (for analysts), and see how many bytes it read.

    python query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1 ORDER BY 1"
    python query.py --csv "SELECT ... " > out.csv
    echo "SELECT ..." | python query.py -

`trips` is every ingested month (the Parquet copies), with all twenty columns of the export plus
`source_month` (the file a row came in: 'YYYY-MM'). To keep a query cheap:

  * name the columns you need (never SELECT *): only those columns are read;
  * filter on tpep_pickup_datetime and/or source_month: files are sorted by pickup time, so whole
    row groups and whole months are skipped.
"""
from __future__ import annotations

import argparse
import sys

import duckdb
import pandas  # noqa: F401  (loaded now so that its own files are not counted as the query's bytes)

from common import TRIPS_DIR, human, io_bytes


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"""CREATE VIEW trips AS
        SELECT * FROM read_parquet('{TRIPS_DIR}/*/trips.parquet', hive_partitioning = true,
                                   hive_types = {{'source_month': VARCHAR}})""")
    return con


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sql", help="a SQL query over the view `trips` ('-' reads it from stdin)")
    ap.add_argument("--csv", action="store_true", help="print the result as CSV")
    args = ap.parse_args()
    sql = sys.stdin.read() if args.sql == "-" else args.sql

    if not any(TRIPS_DIR.glob("*/trips.parquet")):
        sys.exit("no trips ingested yet -- run ingest.py first")
    con = connect()          # opening the view reads the files' footers (their schema)
    b0 = io_bytes()
    rel = con.sql(sql)
    if rel is None:
        print("(no result)")
    elif args.csv:
        rel.df().to_csv(sys.stdout, index=False)
    else:
        print(rel.df().to_string(index=False))
    stored = sum(p.stat().st_size for p in TRIPS_DIR.glob("*/trips.parquet"))
    print(f"-- bytes read by this query: {human(io_bytes() - b0)} of {human(stored)} stored", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
