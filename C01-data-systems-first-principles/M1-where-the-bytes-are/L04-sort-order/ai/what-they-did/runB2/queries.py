# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Sam's two queries in pandas -- on the NEW table (runB2/table/, one folder per pickup day) and, for comparison,
the same questions on the OLD table (the single file).

Run:  python queries.py     -> both queries on both tables: the results, whether they agree, the bytes each read.

`filesystem=` is there only so the bytes can be counted; leave it out in normal use.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.join(HERE, "table")
OLD = os.path.abspath(os.path.join(HERE, "..", "table", "trips.parquet"))


# =============================================================================================
# THE TWO QUERIES ON THE NEW TABLE
# =============================================================================================
def dashboard(day: str, table: str = NEW, filesystem=None) -> pd.DataFrame:
    """One day by pickup time ('2025-07-04'): trips and average tip per payment type."""
    df = pd.read_parquet(
        table,
        columns=["payment_type", "tip_amount"],
        filters=[("pickup_date", "==", day)],          # = the pickup day's folder: one small file is opened
        filesystem=filesystem,
    )
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
              .sort_index())


def airport(location: int = 132, year: int = 2025, table: str = NEW, filesystem=None) -> pd.DataFrame:
    """Pickups at one location (JFK = 132) over a year: trips and average total_amount per month."""
    df = pd.read_parquet(
        table,
        columns=["pickup_date", "total_amount"],
        filters=[("PULocationID", "==", location),     # row-group statistics skip every other location band
                 ("pickup_date", ">=", f"{year}-01-01"),
                 ("pickup_date", "<=", f"{year}-12-31")],
        filesystem=filesystem,
    )
    month = df["pickup_date"].astype(str).str[5:7].astype(int).rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
              .sort_index())


# =============================================================================================
# THE SAME QUESTIONS ON THE OLD TABLE (how they had to be asked of the single file)
# =============================================================================================
def dashboard_old(day: str, table: str = OLD, filesystem=None) -> pd.DataFrame:
    start = pd.Timestamp(day)
    df = pd.read_parquet(
        table,
        columns=["payment_type", "tip_amount"],
        filters=[("tpep_pickup_datetime", ">=", start),
                 ("tpep_pickup_datetime", "<", start + pd.Timedelta(days=1))],
        filesystem=filesystem,
    )
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
              .sort_index())


def airport_old(location: int = 132, year: int = 2025, table: str = OLD, filesystem=None) -> pd.DataFrame:
    df = pd.read_parquet(
        table,
        columns=["tpep_pickup_datetime", "total_amount"],
        filters=[("PULocationID", "==", location),
                 ("tpep_pickup_datetime", ">=", pd.Timestamp(f"{year}-01-01")),
                 ("tpep_pickup_datetime", "<", pd.Timestamp(f"{year + 1}-01-01"))],
        filesystem=filesystem,
    )
    month = df["tpep_pickup_datetime"].dt.month.rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean"))
              .sort_index())


# =============================================================================================
def counted(fn, *args, **kw):
    """Run a query through a filesystem that counts every byte read from the files (footers included)."""
    sys.path.insert(0, HERE)
    from countingfs import CountingFS
    fs = CountingFS()
    out = fn(*args, filesystem=fs.fs, **kw)
    return out, fs.bytes_read


def agree(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Same groups, same counts, same averages (to 1e-12: row order changes the order of a float sum)."""
    return (list(a.index) == list(b.index) and (a.iloc[:, 0].to_numpy() == b.iloc[:, 0].to_numpy()).all()
            and np.allclose(a.iloc[:, 1], b.iloc[:, 1], rtol=1e-12, atol=0))


def main() -> int:
    ok = True
    for title, new_fn, old_fn, args in [
            ("1. dashboard, 4 July 2025", dashboard, dashboard_old, ("2025-07-04",)),
            ("2. airport page, JFK (132), 2025", airport, airport_old, (132, 2025))]:
        new, b_new = counted(new_fn, *args)
        old, b_old = counted(old_fn, *args)
        same = agree(new, old)
        ok &= same
        print(f"=== {title}")
        print(new.to_string(float_format=lambda v: f"{v:.4f}"))
        print(f"bytes read -- old table: {b_old:,}   new table: {b_new:,}   ({b_old / b_new:.0f}x fewer)   "
              f"same answer as the old table: {same}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
