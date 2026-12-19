# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Sam's two queries, in pandas, on the rewritten table.

Both ask Parquet for only the columns they need (`columns=`) and hand the row filter to
the reader (`filters=`), so whole row groups are skipped from their min/max statistics
before anything is decompressed. That is what the new sort order is for.

Run:  python queries.py             -> both queries on the new table, plus a check against
                                       the original table (same answers, how much each read)
      python queries.py --every-day -> also checks the dashboard on all 366 days
"""
import os
import sys
import time

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.join(HERE, "table")  # the folder: one file per pickup month
OLD = os.path.join(HERE, "..", "table", "trips.parquet")


# --- 1. The dashboard: one day, by pickup time -> trips and average tip per payment type
def dashboard(path, day="2025-07-04"):
    start = pd.Timestamp(day)
    if os.path.isdir(path):                       # the new table: open only that month's file
        path = os.path.join(path, f"{start:%Y-%m}.parquet")
    df = pd.read_parquet(
        path,
        columns=["payment_type", "tip_amount"],
        filters=[("tpep_pickup_datetime", ">=", start),
                 ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))],
    )
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
              .sort_index())


# --- 2. The airport page: JFK pickups, whole year -> trips and average total per month
def airport(path, zone=132):
    df = pd.read_parquet(
        path,
        columns=["tpep_pickup_datetime", "total_amount"],
        filters=[("PULocationID", "==", zone)],
    )
    month = df["tpep_pickup_datetime"].dt.to_period("M").rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
              .sort_index())


# --- measuring ---------------------------------------------------------------------------
def bytes_read_by_process():
    with open("/proc/self/io") as f:  # rchar: bytes this process read (page cache or disk)
        return int(next(l for l in f if l.startswith("rchar")).split()[1])


def row_groups_needed(paths, column, keep):
    """Row groups whose min/max for `column` cannot rule the filter out, of all."""
    n = total = 0
    for path in paths:
        md = pq.ParquetFile(path).metadata
        i = md.schema.to_arrow_schema().get_field_index(column)
        n += sum(1 for r in range(md.num_row_groups)
                 if keep(md.row_group(r).column(i).statistics))
        total += md.num_row_groups
    return n, total


def measure(fn, path, repeat=3):
    best, mb = float("inf"), None
    for _ in range(repeat):
        b0, t0 = bytes_read_by_process(), time.perf_counter()
        out = fn(path)
        best = min(best, time.perf_counter() - t0)
        mb = (bytes_read_by_process() - b0) / 1e6
    return out, best, mb


def every_day_matches():
    """The dashboard's answer on the new table equals the original's for EVERY day."""
    days = pd.date_range("2024-12-31", "2025-12-31", freq="D")
    for d in days:
        a, b = dashboard(NEW, d), dashboard(OLD, d)
        pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-12)
    return len(days)


if __name__ == "__main__":
    if "--every-day" in sys.argv:
        print(f"dashboard: same answer as the original on all {every_day_matches()} days")
    pd.set_option("display.width", 120)
    day0, day1 = pd.Timestamp("2025-07-04"), pd.Timestamp("2025-07-05")
    groups = {
        "dashboard": ("tpep_pickup_datetime",
                      lambda s: s.min < day1 and s.max >= day0),
        "airport": ("PULocationID", lambda s: s.min <= 132 <= s.max),
    }
    for name, fn in (("dashboard", dashboard), ("airport", airport)):
        new, t_new, mb_new = measure(fn, NEW)
        print(f"\n=== {name} (new table) ===\n{new}")
        if "--no-compare" in sys.argv:
            continue
        old, t_old, mb_old = measure(fn, OLD)
        pd.testing.assert_frame_equal(new, old, check_exact=False, rtol=1e-12)
        col, keep = groups[name]
        new_files = ([os.path.join(NEW, "2025-07.parquet")] if name == "dashboard" else
                     sorted(os.path.join(NEW, f) for f in os.listdir(NEW)))
        g_new, n_new = row_groups_needed(new_files, col, keep)
        g_old, n_old = row_groups_needed([OLD], col, keep)
        print(f"same answer on the original table: yes")
        print(f"  original: {g_old:>5} of {n_old:>5} row groups, {mb_old:7.1f} MB read, {t_old:6.2f} s")
        print(f"  new     : {g_new:>5} of {n_new:>5} row groups, {mb_new:7.1f} MB read, {t_new:6.2f} s")
