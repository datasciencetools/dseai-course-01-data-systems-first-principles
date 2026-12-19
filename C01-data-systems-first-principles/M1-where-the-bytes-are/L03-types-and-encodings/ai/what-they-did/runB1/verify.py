# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Prove that no value changed: every month of the new store holds exactly the legacy store's rows.

    python verify.py [NEW_STORE] [LEGACY_STORE]

For each month, the new file's rows are rendered in the legacy types (timestamps as the vendor's
'YYYY-MM-DD HH:MM:SS' text, the small integers as the legacy int64 / double) and compared with the legacy file
as MULTISETS, in both directions (DuckDB EXCEPT ALL: every row, every column, duplicates counted, NULL = NULL).
Floats are compared exactly (no tolerance). Row order is not compared: the new store sorts the rows (NOTES.md).
Exit 0 only if all twelve months match whole.
"""
import glob
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "store")
OLD = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "legacy", "store")

# the new store, in the legacy types
AS_LEGACY = """
    VendorID::BIGINT AS VendorID,
    strftime(tpep_pickup_datetime, '%Y-%m-%d %H:%M:%S') AS tpep_pickup_datetime,
    strftime(tpep_dropoff_datetime, '%Y-%m-%d %H:%M:%S') AS tpep_dropoff_datetime,
    passenger_count::DOUBLE AS passenger_count, trip_distance, RatecodeID::DOUBLE AS RatecodeID,
    store_and_fwd_flag, PULocationID::BIGINT AS PULocationID, DOLocationID::BIGINT AS DOLocationID,
    payment_type::BIGINT AS payment_type, fare_amount, extra, mta_tax, tip_amount, tolls_amount,
    improvement_surcharge, total_amount, congestion_surcharge, Airport_fee, cbd_congestion_fee
"""

con = duckdb.connect()
tmp = os.path.join(HERE, ".duckdb-tmp")
con.execute(f"SET memory_limit='2500MB'; SET threads=4; SET enable_progress_bar=false; SET temp_directory='{tmp}'")

def one(sql):
    return con.sql(sql).fetchall()[0][0]


old_files = sorted(glob.glob(os.path.join(OLD, "*.parquet")))
ok = True
for old in old_files:
    new = os.path.join(NEW, os.path.basename(old))
    if not os.path.exists(new):
        print("MISSING", new); ok = False; continue
    n_old = one(f"SELECT count(*) FROM '{old}'")
    n_new = one(f"SELECT count(*) FROM '{new}'")
    lost = one(f"SELECT count(*) FROM (SELECT * FROM '{old}' EXCEPT ALL SELECT {AS_LEGACY} FROM '{new}')")
    added = one(f"SELECT count(*) FROM (SELECT {AS_LEGACY} FROM '{new}' EXCEPT ALL SELECT * FROM '{old}')")
    good = n_old == n_new and lost == 0 and added == 0
    ok &= good
    print(f"{os.path.basename(old)}  rows legacy {n_old:>9,}  new {n_new:>9,}  only-in-legacy {lost}  only-in-new {added}  "
          f"{'IDENTICAL' if good else 'DIFFERENT'}", flush=True)
print("ALL MONTHS IDENTICAL" if ok and old_files else "FAILED")
sys.exit(0 if ok and old_files else 1)
