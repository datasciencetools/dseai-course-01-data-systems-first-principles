#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 - any other question of the same trips (for analysts).

    python query.py "SELECT payment_type, count(*), avg(tip_amount) FROM trips GROUP BY 1 ORDER BY 1"
    python query.py -f my_question.sql
    python query.py --csv "SELECT ..."  > result.csv

`trips` is every row of every ingested monthly file, all 20 vendor columns
plus `source_month` (the file a row came from, e.g. '2025-03'). `daily_fares`
is the tile's per-day table.

It reads the Parquet copy in store/trips/, never the CSV files: only the
columns a question names are read, and a filter on tpep_pickup_datetime (the
files are sorted by it) or on source_month skips the rest. After the result
it prints the bytes the question read, on stderr.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import duckdb
import pandas  # noqa: F401  (loaded up front so its own files are not counted as query bytes)

HERE = Path(__file__).resolve().parent


def rchar() -> int:
    """Bytes this process has asked the OS to read so far (Linux)."""
    try:
        with open("/proc/self/io") as f:
            for line in f:
                if line.startswith("rchar:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return -1


def connect(store: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(
        f"CREATE VIEW trips AS SELECT * FROM read_parquet('{store}/trips/*/*.parquet', hive_partitioning = true)"
    )
    con.execute(
        f"""CREATE VIEW daily_fares AS
            SELECT * FROM read_csv('{store}/fares_tile.csv.gz', comment = '#', header = true)"""
    )
    return con


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sql", nargs="?")
    ap.add_argument("-f", "--file")
    ap.add_argument("--csv", action="store_true", help="print the result as CSV")
    ap.add_argument("--store", default=os.environ.get("FARES_STORE_DIR", str(HERE / "store")))
    args = ap.parse_args()
    sql = Path(args.file).read_text() if args.file else args.sql
    if not sql:
        ap.error("give a SQL statement or -f FILE")
    con = connect(Path(args.store))
    before = rchar()
    rel = con.sql(sql)
    if rel is not None:
        if args.csv:
            rel.df().to_csv(sys.stdout, index=False)
        else:
            print(rel.df().to_string(index=False))
    after = rchar()
    if before >= 0:
        print(f"-- bytes read from storage by this question: {after - before:,}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
