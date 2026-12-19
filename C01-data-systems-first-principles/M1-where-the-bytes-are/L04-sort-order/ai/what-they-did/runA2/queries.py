# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Sam's two queries, in pandas, on the rewritten table.

The two functions are the whole answer; the rest of the file (run it: `python queries.py`) checks them:
it runs both on the original table and on the new one, shows the results are identical, and measures
how much of each file each query has to read.
"""
from pathlib import Path
import time

import pandas as pd

HERE = Path(__file__).resolve().parent
NEW = HERE / "table" / "trips.parquet"
OLD = HERE.parent / "table" / "trips.parquet"            # the original, only read


# --- 1. The dashboard: one day (by pickup time), trips and average tip per payment type ------------
def dashboard(day: str, path=NEW) -> pd.DataFrame:
    start = pd.Timestamp(day)
    df = pd.read_parquet(
        path,
        columns=["payment_type", "tip_amount"],          # read 2 of 20 columns
        filters=[("tpep_pickup_datetime", ">=", start),   # pushed down: row groups outside
                 ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))],  # the day are skipped
    )
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
              .sort_index())


# --- 2. The airport page: JFK pickups, 2025, trips and average total_amount per month ---------------
def jfk_by_month(path=NEW) -> pd.DataFrame:
    df = pd.read_parquet(
        path,
        columns=["tpep_pickup_datetime", "total_amount"],
        filters=[("PULocationID", "==", 132),
                 ("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01")),  # 2 JFK trips are
                 ("tpep_pickup_datetime", "<", pd.Timestamp("2026-01-01"))],  # dated 31 Dec 2024
    )
    month = df["tpep_pickup_datetime"].dt.to_period("M").rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
              .sort_index())


# --- checks ---------------------------------------------------------------------------------------
def read_cost(path, columns, filt):
    """Row groups a filtered read must open, and the compressed bytes of the columns it reads there."""
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq
    frag = next(ds.dataset(path, format="parquet").get_fragments())
    kept = [rg.id for f in frag.split_by_row_group(filt) for rg in f.row_groups]
    meta = pq.ParquetFile(path).metadata
    names = [meta.schema.column(i).name for i in range(meta.num_columns)]
    idx = [names.index(c) for c in columns]
    nbytes = sum(meta.row_group(r).column(i).total_compressed_size for r in kept for i in idx)
    return len(kept), meta.num_row_groups, nbytes


def best_time(fn, *a, n=5):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(*a); ts.append(time.perf_counter() - t)
    return min(ts)


if __name__ == "__main__":
    import pyarrow.dataset as ds
    pd.set_option("display.width", 120)
    p = ds.field("tpep_pickup_datetime")

    print("1. dashboard('2025-07-04') on the new table:")
    print(dashboard("2025-07-04"), "\n")
    print("2. jfk_by_month() on the new table:")
    print(jfk_by_month(), "\n")

    # identical answers on the old and new files (the rewrite only moved rows)
    for day in ["2025-01-01", "2025-07-04", "2025-12-31"]:
        pd.testing.assert_frame_equal(dashboard(day, OLD), dashboard(day, NEW), check_exact=False, rtol=1e-12)
    pd.testing.assert_frame_equal(jfk_by_month(OLD), jfk_by_month(NEW), check_exact=False, rtol=1e-12)
    print("same results on the original and the new table (3 days checked, and the JFK months)\n")

    day = pd.Timestamp("2025-07-04")
    q1 = (["tpep_pickup_datetime", "payment_type", "tip_amount"],
          (p >= day) & (p < day + pd.Timedelta(days=1)))
    q2 = (["PULocationID", "tpep_pickup_datetime", "total_amount"],
          (ds.field("PULocationID") == 132) & (p >= pd.Timestamp("2025-01-01")) & (p < pd.Timestamp("2026-01-01")))
    print(f"{'':28}{'row groups read':>18}{'MB read':>10}{'time (best of 5)':>19}")
    for name, (cols, filt), fn, args in [("dashboard 4 Jul", q1, dashboard, ("2025-07-04",)),
                                         ("JFK by month", q2, jfk_by_month, ())]:
        for label, path in [("original", OLD), ("new", NEW)]:
            k, total, nb = read_cost(path, cols, filt)
            t = best_time(fn, *args, path)
            print(f"{name + ' / ' + label:28}{f'{k} of {total}':>18}{nb / 1e6:>10.1f}{t:>17.3f} s")

    # every day of the year on the new table: how many row groups the dashboard opens
    counts = []
    for d in pd.date_range("2025-01-01", "2025-12-31"):
        counts.append(read_cost(NEW, q1[0], (p >= d) & (p < d + pd.Timedelta(days=1)))[0])
    s = pd.Series(counts)
    print(f"\ndashboard, all 365 days, new table: row groups read min {s.min()}, median {s.median():.0f}, max {s.max()}")
