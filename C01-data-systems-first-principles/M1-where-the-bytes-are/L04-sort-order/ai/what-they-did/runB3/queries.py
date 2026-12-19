# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Sam's two queries, in pandas, on the new table (table/pickup_date=YYYY-MM-DD/trips.parquet).

    python queries.py dashboard 2025-07-04
    python queries.py airport

The day lives in the folder name (`pickup_date`), so filtering on it makes pandas
open only that day's file. PULocationID is sorted inside each file with row groups
cut at location boundaries, so the JFK filter skips every row group without JFK.
"""
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

TABLE = Path(__file__).resolve().parent / "table"
# Read the folder names as plain text dates ("2025-07-04"), not guessed types.
PARTS = ds.partitioning(pa.schema([("pickup_date", pa.string())]), flavor="hive")
JFK = 132


def dashboard(day, table=TABLE):
    """One day of pickups: number of trips and average tip, by payment type."""
    day = pd.Timestamp(day).strftime("%Y-%m-%d")
    df = pd.read_parquet(table, partitioning=PARTS,
                         columns=["payment_type", "tip_amount"],
                         filters=[("pickup_date", "==", day)])
    return (df.groupby("payment_type")
              .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean")))


def airport(year=2025, table=TABLE):
    """JFK pickups (PULocationID 132), one year: number of trips and average total, by month."""
    df = pd.read_parquet(table, partitioning=PARTS,
                         columns=["pickup_date", "total_amount"],
                         filters=[("PULocationID", "==", JFK),
                                  ("pickup_date", ">=", f"{year}-01-01"),
                                  ("pickup_date", "<", f"{year + 1}-01-01")])
    month = df["pickup_date"].astype(str).str[5:7].astype(int).rename("month")
    return (df.groupby(month)
              .agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean")))


if __name__ == "__main__":
    print(dashboard(sys.argv[2]) if sys.argv[1] == "dashboard" else airport())
