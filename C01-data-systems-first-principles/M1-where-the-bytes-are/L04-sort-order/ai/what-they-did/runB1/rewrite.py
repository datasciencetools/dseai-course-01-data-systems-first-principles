# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite the 2025 trips table so the dashboard and the airport page read far fewer bytes.

Layout written (the same 48,722,594 rows and the same 20 columns, untouched values):

    table/pickup_date=YYYY-MM-DD/part-0.parquet     one file per pickup day (Hive-style folder)

  * One file per pickup DAY. The dashboard opens exactly one file; the day and the month come
    from the folder name, so neither query has to read the pickup-timestamp column (the
    largest column in the table) at all.
  * Inside a day, rows are sorted by PULocationID, then payment_type, then pickup time, and cut
    into row groups of ROW_GROUP_ROWS rows. The airport page reads, in each day file, only the
    row group(s) whose PULocationID min/max covers 132. Sorting by payment_type next makes the
    two columns the dashboard reads compress to very little.
  * ZSTD compression as before (level raised), Parquet 2.6, statistics on every column.

Usage:  python rewrite.py [--src PATH] [--out DIR] [--row-group-rows N]
"""
import argparse
import os
import shutil
import sys
import time
import warnings

warnings.filterwarnings("ignore", message="Arrow output on a DB-API result")

import duckdb
import pyarrow.parquet as pq

SRC = "/work/trial/table/trips.parquet"
HERE = os.path.dirname(os.path.abspath(__file__))
ROW_GROUP_ROWS = 8_192   # swept 4k/8k/16k/32k: 8k read the least (see REPLY.md)
ZSTD_LEVEL = 9


def write_table(src, out, row_group_rows, zstd_level=ZSTD_LEVEL, verbose=True):
    if os.path.abspath(out).startswith(os.path.dirname(os.path.abspath(src))):
        sys.exit("refusing to write next to the source table")
    tmp = out + ".writing"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)

    con = duckdb.connect()
    con.execute("SET memory_limit='5GB'")
    con.execute("SET threads=8")
    con.execute(f"SET temp_directory='{os.path.join(HERE, '.duckdb_tmp')}'")
    con.execute(f"CREATE VIEW src AS SELECT * FROM read_parquet('{src}')")
    cols = [r[0] for r in con.execute("DESCRIBE src").fetchall()]
    days = [r[0] for r in con.execute(
        "SELECT DISTINCT CAST(tpep_pickup_datetime AS DATE) d FROM src ORDER BY d").fetchall()]

    t0 = time.time()
    n_total = 0
    for i, d in enumerate(days):
        # half-open day range on the raw timestamp, so the source's row-group statistics prune
        tbl = con.execute(
            f"""SELECT {', '.join(cols)} FROM src
                WHERE tpep_pickup_datetime >= ?::TIMESTAMP
                  AND tpep_pickup_datetime <  ?::TIMESTAMP + INTERVAL 1 DAY
                ORDER BY PULocationID, payment_type, tpep_pickup_datetime,
                         tpep_dropoff_datetime, VendorID, DOLocationID, total_amount""",
            [str(d), str(d)]).to_arrow_table()
        part = os.path.join(tmp, f"pickup_date={d.isoformat()}")
        os.makedirs(part)
        pq.write_table(
            tbl, os.path.join(part, "part-0.parquet"),
            row_group_size=row_group_rows,
            compression="zstd", compression_level=zstd_level,
            version="2.6", write_statistics=True,
        )
        n_total += tbl.num_rows
        if verbose and (i % 50 == 0 or i == len(days) - 1):
            print(f"  {i + 1:3d}/{len(days)} {d}  rows so far {n_total:,}  {time.time() - t0:.0f}s", flush=True)

    n_src = con.execute("SELECT count(*) FROM src").fetchone()[0]
    if n_total != n_src:
        sys.exit(f"row count mismatch: wrote {n_total}, source has {n_src}")
    shutil.rmtree(out, ignore_errors=True)
    os.rename(tmp, out)
    return n_total


def verify(src, out):
    """Same rows, same values, same schema: row count, an order-independent sum of a hash of
    every whole row (float SUMs are not compared: they change in the last digits with row order),
    the column types, and each row's folder date against its own pickup timestamp."""
    con = duckdb.connect()
    con.execute("SET memory_limit='5GB'")
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}')").fetchall()]
    h = f"count(*), sum(hash({', '.join(cols)})::HUGEINT)"
    a = con.execute(f"SELECT {h} FROM read_parquet('{src}')").fetchone()
    b = con.execute(f"SELECT {h} FROM read_parquet('{out}/*/*.parquet', hive_partitioning=false)").fetchone()
    c = con.execute(
        f"SELECT count(*) FROM read_parquet('{out}/*/*.parquet', hive_partitioning=true) "
        f"WHERE CAST(tpep_pickup_datetime AS DATE) <> CAST(pickup_date AS DATE)").fetchone()[0]
    sa = pq.read_schema(src).remove_metadata()
    sb = pq.read_schema(os.path.join(out, "pickup_date=2025-07-04", "part-0.parquet")).remove_metadata()
    print("  same schema:", sa.equals(sb))
    print("  source :", a)
    print("  rewrite:", b)
    print("  rows whose folder date differs from their pickup date:", c)
    return a == b and c == 0 and sa.equals(sb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=os.path.join(HERE, "table"))
    ap.add_argument("--row-group-rows", type=int, default=ROW_GROUP_ROWS)
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args()
    if a.verify_only:
        ok = verify(a.src, a.out)
        print("VERIFIED: identical rows" if ok else "VERIFY FAILED")
        sys.exit(0 if ok else 1)
    print(f"writing {a.out} (row groups of {a.row_group_rows:,} rows)")
    n = write_table(a.src, a.out, a.row_group_rows)
    print(f"wrote {n:,} rows")
    if not a.no_verify:
        ok = verify(a.src, a.out)
        print("VERIFIED: identical rows" if ok else "VERIFY FAILED")
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
