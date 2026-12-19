# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The two queries, on the new table (what to use from now on) and on the table as it is now
(for comparison), each run through a filesystem that counts every byte read from disk.

    python queries.py [--table DIR] [--day 2025-07-04]
"""
import argparse
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from countingfs import counting_fs  # noqa: E402

NEW = os.path.join(HERE, "table")
OLD = "/work/trial/table/trips.parquet"
JFK = 132


# ---------------------------------------------------------------- the two queries, new table
def dashboard(day, table=NEW, filesystem=None):
    """Trips and average tip by payment type, for one pickup day ('YYYY-MM-DD')."""
    df = pd.read_parquet(
        table, filesystem=filesystem,
        columns=["payment_type", "tip_amount"],
        filters=[("pickup_date", "=", day)],
    )
    return (df.groupby("payment_type")["tip_amount"]
              .agg(trips="size", avg_tip="mean").reset_index())


def airport(table=NEW, filesystem=None, location=JFK, year="2025"):
    """Trips and average total_amount by pickup month, for one pickup zone, over one year."""
    df = pd.read_parquet(
        table, filesystem=filesystem,
        columns=["pickup_date", "total_amount"],
        filters=[("PULocationID", "=", location),
                 ("pickup_date", ">=", f"{year}-01-01"),
                 ("pickup_date", "<=", f"{year}-12-31")],
    )
    month = df["pickup_date"].astype(str).str[:7].rename("month")
    return (df.groupby(month)["total_amount"]
              .agg(trips="size", avg_total="mean").reset_index())


# ---------------------------------------------------------------- the same, on the table as it is now
def dashboard_old(day, table=OLD, filesystem=None):
    start = pd.Timestamp(day)
    df = pd.read_parquet(
        table, filesystem=filesystem,
        columns=["payment_type", "tip_amount"],
        filters=[("tpep_pickup_datetime", ">=", start),
                 ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))],
    )
    return (df.groupby("payment_type")["tip_amount"]
              .agg(trips="size", avg_tip="mean").reset_index())


def airport_old(table=OLD, filesystem=None, location=JFK, year=2025):
    df = pd.read_parquet(
        table, filesystem=filesystem,
        columns=["tpep_pickup_datetime", "total_amount"],
        filters=[("PULocationID", "=", location),
                 ("tpep_pickup_datetime", ">=", pd.Timestamp(f"{year}-01-01")),
                 ("tpep_pickup_datetime", "<", pd.Timestamp(f"{year + 1}-01-01"))],
    )
    month = df["tpep_pickup_datetime"].dt.strftime("%Y-%m").rename("month")
    return (df.groupby(month)["total_amount"]
              .agg(trips="size", avg_total="mean").reset_index())


def measured(fn, *args, **kw):
    fs, counter = counting_fs()
    out = fn(*args, filesystem=fs, **kw)
    return out, counter.bytes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default=NEW)
    ap.add_argument("--day", default="2025-07-04")
    a = ap.parse_args()
    pd.set_option("display.width", 120)

    rows = []
    for name, f_new, f_old, args in [
        (f"dashboard ({a.day})", dashboard, dashboard_old, (a.day,)),
        ("airport (JFK, 2025)", airport, airport_old, ()),
    ]:
        r_old, b_old = measured(f_old, *args)
        r_new, b_new = measured(f_new, *args, table=a.table)
        same = (r_old.iloc[:, 0].astype(str).tolist() == r_new.iloc[:, 0].astype(str).tolist()
                and (r_old.iloc[:, 1] == r_new.iloc[:, 1]).all()
                and ((r_old.iloc[:, 2] - r_new.iloc[:, 2]).abs() < 1e-9).all())
        print(f"\n== {name}: result on new table (identical to old: {same})")
        print(r_new.to_string(index=False))
        rows.append((name, b_old, b_new))

    print("\n== bytes read from disk (footer + column chunks the reader fetched)")
    print(f"{'query':28s} {'current table':>16s} {'new table':>14s} {'ratio':>8s}")
    for name, o, n in rows:
        print(f"{name:28s} {o:16,d} {n:14,d} {o / n:7.1f}x")
    (d_o, d_n), (a_o, a_n) = [(o, n) for _, o, n in rows]
    print(f"\nper day at 500 dashboards + 50 airport pages: "
          f"current {(500 * d_o + 50 * a_o) / 1e9:.2f} GB, new {(500 * d_n + 50 * a_n) / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
