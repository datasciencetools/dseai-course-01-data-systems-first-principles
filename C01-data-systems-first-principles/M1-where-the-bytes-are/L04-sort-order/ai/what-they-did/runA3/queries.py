# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Sam's two queries, in pandas, on the rewritten table.

The two things that make them read less are `columns=` (3 of the 20 columns) and `filters=`
(pyarrow checks each row group's min/max and skips the ones that cannot match) -- the new
table's sort order is what lets `filters=` skip most of the file.

Run:  python queries.py            -> both queries on the new table
      python queries.py --compare  -> also on the original, with timings and bytes read
"""
import sys
import time

import pandas as pd
import pyarrow.parquet as pq

NEW = "/work/trial/runA3/table/trips.parquet"
OLD = "/work/trial/table/trips.parquet"


# 1. The dashboard: one day by pickup time -> trips and average tip per payment type
def dashboard(day, path=NEW):
    start = pd.Timestamp(day)
    df = pd.read_parquet(
        path,
        columns=["payment_type", "tip_amount"],
        filters=[("tpep_pickup_datetime", ">=", start),
                 ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))],
    )
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
              .sort_index())


# 2. The airport page: JFK pickups in 2025 -> trips and average total_amount per month
def airport(path=NEW, zone=132):
    df = pd.read_parquet(
        path,
        columns=["tpep_pickup_datetime", "total_amount"],
        filters=[("PULocationID", "==", zone),
                 ("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01")),
                 ("tpep_pickup_datetime", "<", pd.Timestamp("2026-01-01"))],
    )
    month = df["tpep_pickup_datetime"].dt.month.rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
              .sort_index())


# --- measuring only: what each query reads, from the files' own row-group statistics ---
def bytes_read(path, needed, keep):
    """Compressed bytes of the `needed` columns in the row groups whose min/max pass `keep`."""
    md = pq.ParquetFile(path).metadata
    ix = {md.schema.column(i).name: i for i in range(md.num_columns)}
    hit = tot = rgs = 0
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        size = sum(rg.column(ix[c]).total_compressed_size for c in needed)
        tot += size
        st = {c: rg.column(ix[c]).statistics for c in ix}
        if keep(st):
            hit += size
            rgs += 1
    return hit, tot, rgs, md.num_row_groups


def timed(f, *a, n=5):
    f(*a)  # warm the OS cache, so both files are compared from memory
    t = time.perf_counter()
    for _ in range(n):
        r = f(*a)
    return r, (time.perf_counter() - t) / n


if __name__ == "__main__":
    pd.set_option("display.float_format", "{:.4f}".format)
    print("1. Dashboard, 4 July 2025\n", dashboard("2025-07-04"), "\n")
    print("2. JFK pickups (PULocationID 132), 2025\n", airport(), "\n")

    if "--compare" in sys.argv:
        d0, d1 = pd.Timestamp("2025-07-04"), pd.Timestamp("2025-07-05")
        day_keep = lambda s: (s["tpep_pickup_datetime"].min < d1 and s["tpep_pickup_datetime"].max >= d0)
        jfk_keep = lambda s: (s["PULocationID"].min <= 132 <= s["PULocationID"].max)
        for name, path in (("original", OLD), ("rewritten", NEW)):
            dash, td = timed(dashboard, "2025-07-04", path)
            air, ta = timed(airport, path)
            pd.testing.assert_frame_equal(dash, dashboard("2025-07-04", NEW))
            pd.testing.assert_frame_equal(air, airport(NEW))
            h1, t1, r1, n = bytes_read(path, ["tpep_pickup_datetime", "payment_type", "tip_amount"], day_keep)
            h2, t2, r2, _ = bytes_read(path, ["PULocationID", "tpep_pickup_datetime", "total_amount"], jfk_keep)
            print(f"{name:>9}: dashboard {td*1000:6.0f} ms, reads {r1:4}/{n} row groups, {h1/1e6:6.1f} MB | "
                  f"airport {ta*1000:6.0f} ms, reads {r2:4}/{n} row groups, {h2/1e6:6.1f} MB")
        print("same answers from both files: yes")
